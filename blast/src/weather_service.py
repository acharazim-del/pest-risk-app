import json
import logging
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import requests

from .data_models import EnvironmentalData
from .database import get_db
from .gdd import calc_degree_day_simple, calc_degree_day_sine

logger = logging.getLogger(__name__)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"


def estimate_leaf_wetness_series(
    temps: List[Optional[float]],
    rhs: List[Optional[float]],
    dew_points: List[Optional[float]],
    rains: List[Optional[float]],
    winds: List[Optional[float]],
) -> List[float]:
    """
    Estimate hourly leaf wetness (0.0 or 1.0) using rain, dewpoint depression,
    calm high-RH condensation, and a 1-hour post-rain drying carry-over.
    All temps/dewpoints are in °F, winds in mph, rain in inches.
    """
    n = len(temps)
    result: List[float] = []
    prev_rain = False

    for i in range(n):
        t = temps[i] if i < len(temps) else None
        rh = rhs[i] if i < len(rhs) else None
        dp = dew_points[i] if i < len(dew_points) else None
        rain = rains[i] if i < len(rains) else 0.0
        wind = winds[i] if i < len(winds) else None

        is_rain = rain is not None and rain > 0.0
        dew_condensation = (
            t is not None and dp is not None and (t - dp) <= 2.0
        )
        calm_humid = (
            rh is not None and rh >= 90.0 and (wind is None or wind < 7.0)
        )
        post_rain_damp = (
            prev_rain
            and rh is not None
            and rh >= 80.0
            and (wind is None or wind < 8.0)
        )

        wet = 1.0 if (is_rain or dew_condensation or calm_humid or post_rain_damp) else 0.0
        result.append(wet)
        prev_rain = is_rain

    return result


class WeatherService:
    def __init__(self):
        self.base_url = FORECAST_URL
        self.archive_url = ARCHIVE_URL
        self.stations_path = (
            Path(__file__).parent.parent / "data" / "weather_stations.json"
        )
        self.stations = self._load_stations()

    def _load_stations(self) -> list:
        try:
            with open(self.stations_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning("Could not load weather stations: %s", e)
            return []

    def find_closest_station(self, lat: float, lon: float) -> Optional[dict]:
        if not self.stations:
            return None
        closest = None
        min_dist = float("inf")
        for station in self.stations:
            dist = math.sqrt(
                (station["latitude"] - lat) ** 2 + (station["longitude"] - lon) ** 2
            )
            if dist < min_dist:
                min_dist = dist
                closest = station
        return closest

    def _store_weather_data(
        self, station_id: str, hourly_data: dict, keep_history: bool = False
    ) -> None:
        """Stores hourly weather data with upgraded LWD and soil metrics into SQLite."""
        conn = get_db()
        try:
            cursor = conn.cursor()
            times = hourly_data.get("time", [])
            temps = hourly_data.get("temperature_2m", [])
            rhs = hourly_data.get("relative_humidity_2m") or hourly_data.get(
                "relativehumidity_2m", []
            )
            dew_points = hourly_data.get("dew_point_2m", [])
            rains = hourly_data.get("rain", [])
            winds = hourly_data.get("wind_speed_10m") or hourly_data.get(
                "windspeed_10m", []
            )
            clouds = hourly_data.get("cloud_cover") or hourly_data.get("cloudcover", [])
            et0s = hourly_data.get("et0_fao_evapotranspiration", [])

            # Normalize Forecast vs Archive soil variable names
            soil_t = (
                hourly_data.get("soil_temperature_0_to_7cm")
                or hourly_data.get("soil_temperature_6cm")
                or hourly_data.get("soil_temperature_0cm")
                or []
            )
            sm_0_7 = (
                hourly_data.get("soil_moisture_0_to_7cm")
                or hourly_data.get("soil_moisture_3_to_9cm")
                or hourly_data.get("soil_moisture_0_to_1cm")
                or []
            )
            sm_7_28 = (
                hourly_data.get("soil_moisture_7_to_28cm")
                or hourly_data.get("soil_moisture_9_to_27cm")
                or []
            )
            sm_28_100 = (
                hourly_data.get("soil_moisture_28_to_100cm")
                or hourly_data.get("soil_moisture_27_to_81cm")
                or []
            )

            lwd = estimate_leaf_wetness_series(temps, rhs, dew_points, rains, winds)

            records = []
            for i in range(len(times)):
                if i < len(temps) and i < len(rhs):
                    records.append(
                        (
                            times[i],
                            temps[i],
                            rhs[i],
                            dew_points[i] if i < len(dew_points) else None,
                            rains[i] if i < len(rains) else 0.0,
                            lwd[i],
                            winds[i] if i < len(winds) else None,
                            clouds[i] if i < len(clouds) else None,
                            et0s[i] if i < len(et0s) else None,
                            soil_t[i] if i < len(soil_t) else None,
                            sm_0_7[i] if i < len(sm_0_7) else None,
                            sm_7_28[i] if i < len(sm_7_28) else None,
                            sm_28_100[i] if i < len(sm_28_100) else None,
                            station_id,
                        )
                    )

            cursor.executemany(
                """
                INSERT OR REPLACE INTO weather_hourly (
                    timestamp, temp, rh, dew_point, rainfall, leaf_wetness,
                    wind_speed, cloud_cover, et0,
                    soil_temp_0_7, soil_moisture_0_7, soil_moisture_7_28, soil_moisture_28_100,
                    station_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                records,
            )

            if not keep_history:
                cursor.execute(
                    """
                    DELETE FROM weather_hourly
                    WHERE timestamp < datetime('now', '-21 days')
                      AND station_id = ?
                    """,
                    (station_id,),
                )
            conn.commit()
        except Exception as e:
            logger.warning("Error storing hourly weather data: %s", e)
        finally:
            conn.close()

    def _store_daily_data(
        self,
        station_id: str,
        daily_data: dict,
        hourly_soil_daily: Optional[Dict[str, dict]] = None,
    ) -> None:
        """Stores daily summaries using Baskerville-Emin single-sine GDD into SQLite."""
        conn = get_db()
        try:
            cursor = conn.cursor()
            dates = daily_data.get("time", [])
            tmaxs = daily_data.get("temperature_2m_max", [])
            tmins = daily_data.get("temperature_2m_min", [])
            precips = daily_data.get("precipitation_sum", [])
            et0s = daily_data.get("et0_fao_evapotranspiration", [])
            sm_surf_daily = daily_data.get("soil_moisture_0_to_7cm_mean", [])
            sm_root_daily = daily_data.get("soil_moisture_28_to_100cm_mean", [])

            records = []
            for i, d_str in enumerate(dates):
                if i >= len(tmaxs) or i >= len(tmins):
                    continue
                tmax = tmaxs[i]
                tmin = tmins[i]
                if tmax is None or tmin is None:
                    continue

                precip = precips[i] if i < len(precips) and precips[i] is not None else 0.0
                et0 = et0s[i] if i < len(et0s) else None

                gdd50 = calc_degree_day_sine(tmax, tmin, 50.0)
                gdd32 = calc_degree_day_sine(tmax, tmin, 32.0)
                gdd55 = calc_degree_day_sine(tmax, tmin, 55.0)
                gdd_simple_50 = calc_degree_day_simple(tmax, tmin, 50.0)

                h_soil = (hourly_soil_daily or {}).get(d_str, {})
                soil_t_mean = h_soil.get("soil_temp_mean")
                sm_surf = (
                    sm_surf_daily[i]
                    if i < len(sm_surf_daily) and sm_surf_daily[i] is not None
                    else h_soil.get("sm_surface")
                )
                sm_root = (
                    sm_root_daily[i]
                    if i < len(sm_root_daily) and sm_root_daily[i] is not None
                    else h_soil.get("sm_root")
                )

                records.append(
                    (
                        d_str,
                        station_id,
                        tmax,
                        tmin,
                        gdd50,
                        gdd32,
                        gdd55,
                        gdd_simple_50,
                        precip,
                        et0,
                        soil_t_mean,
                        sm_surf,
                        sm_root,
                    )
                )

            if records:
                cursor.executemany(
                    """
                    INSERT INTO daily_summary (
                        date, station_id, tmax, tmin,
                        gdd_base_50, gdd_base_32, gdd_base_55, gdd_simple_50,
                        rainfall_total, et0_total, soil_temp_mean,
                        soil_moisture_surface, soil_moisture_root
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(date, station_id) DO UPDATE SET
                        tmax = excluded.tmax,
                        tmin = excluded.tmin,
                        gdd_base_50 = excluded.gdd_base_50,
                        gdd_base_32 = excluded.gdd_base_32,
                        gdd_base_55 = excluded.gdd_base_55,
                        gdd_simple_50 = excluded.gdd_simple_50,
                        rainfall_total = excluded.rainfall_total,
                        et0_total = COALESCE(excluded.et0_total, daily_summary.et0_total),
                        soil_temp_mean = COALESCE(excluded.soil_temp_mean, daily_summary.soil_temp_mean),
                        soil_moisture_surface = COALESCE(excluded.soil_moisture_surface, daily_summary.soil_moisture_surface),
                        soil_moisture_root = COALESCE(excluded.soil_moisture_root, daily_summary.soil_moisture_root)
                    """,
                    records,
                )
                conn.commit()
        except Exception as e:
            logger.warning("Error storing daily summary data: %s", e)
        finally:
            conn.close()

    def ensure_ytd_daily_data(
        self, lat: float, lon: float, station_id: str, target_date: str
    ) -> None:
        """
        Ensures `daily_summary` has complete Jan 1 -> target_date records for
        the target calendar year so YTD GDD models never suffer from 92-day truncation.
        """
        t_dt = datetime.strptime(target_date, "%Y-%m-%d").date()
        jan1 = datetime(t_dt.year, 1, 1).date()
        today = datetime.now().date()
        archive_end = min(t_dt, today - timedelta(days=2))
        if archive_end < jan1:
            return

        expected_days = (archive_end - jan1).days + 1
        conn = get_db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM daily_summary
                WHERE station_id = ?
                  AND date >= ?
                  AND date <= ?
                  AND tmax IS NOT NULL
                """,
                (station_id, jan1.isoformat(), archive_end.isoformat()),
            )
            existing_cnt = cur.fetchone()["cnt"]
        finally:
            conn.close()

        if existing_cnt >= expected_days - 1:
            return

        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": jan1.isoformat(),
            "end_date": archive_end.isoformat(),
            "daily": (
                "temperature_2m_max,temperature_2m_min,precipitation_sum,"
                "et0_fao_evapotranspiration,soil_moisture_0_to_7cm_mean,"
                "soil_moisture_28_to_100cm_mean"
            ),
            "temperature_unit": "fahrenheit",
            "precipitation_unit": "inch",
            "timezone": "America/New_York",
        }
        try:
            resp = requests.get(self.archive_url, params=params, timeout=15)
            resp.raise_for_status()
            daily = resp.json().get("daily", {})
            if daily:
                self._store_daily_data(station_id, daily)
        except Exception as e:
            logger.warning("YTD Archive GDD backfill failed: %s", e)

    def fetch_multiyear_climate(
        self,
        lat: float,
        lon: float,
        station_id: str,
        end_date: Optional[str] = None,
        years: int = 5,
    ) -> List[dict]:
        """
        Fetches and caches `years` full years of daily climate data (precip, ET0,
        Tmax, Tmin, surface & root-zone soil moisture) in `historical_daily_climate`
        for multi-year compounding drought & saturation root-stress modeling.
        """
        today = datetime.now().date()
        if end_date:
            end_dt = min(
                datetime.strptime(end_date, "%Y-%m-%d").date(),
                today - timedelta(days=2),
            )
        else:
            end_dt = today - timedelta(days=2)

        start_dt = datetime(end_dt.year - years, 1, 1).date()
        expected_days = (end_dt - start_dt).days + 1

        conn = get_db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM historical_daily_climate
                WHERE station_id = ? AND date >= ? AND date <= ?
                """,
                (station_id, start_dt.isoformat(), end_dt.isoformat()),
            )
            cached_cnt = cur.fetchone()["cnt"]
        finally:
            conn.close()

        if cached_cnt < expected_days - 10:
            params = {
                "latitude": lat,
                "longitude": lon,
                "start_date": start_dt.isoformat(),
                "end_date": end_dt.isoformat(),
                "daily": (
                    "temperature_2m_max,temperature_2m_min,precipitation_sum,"
                    "et0_fao_evapotranspiration,soil_moisture_0_to_7cm_mean,"
                    "soil_moisture_28_to_100cm_mean"
                ),
                "temperature_unit": "fahrenheit",
                "precipitation_unit": "inch",
                "timezone": "America/New_York",
            }
            try:
                resp = requests.get(self.archive_url, params=params, timeout=25)
                resp.raise_for_status()
                daily = resp.json().get("daily", {})
                dates = daily.get("time", [])
                tmaxs = daily.get("temperature_2m_max", [])
                tmins = daily.get("temperature_2m_min", [])
                precips = daily.get("precipitation_sum", [])
                et0s = daily.get("et0_fao_evapotranspiration", [])
                sm_s = daily.get("soil_moisture_0_to_7cm_mean", [])
                sm_r = daily.get("soil_moisture_28_to_100cm_mean", [])

                rows = []
                for i, d_str in enumerate(dates):
                    rows.append(
                        (
                            d_str,
                            station_id,
                            tmaxs[i] if i < len(tmaxs) else None,
                            tmins[i] if i < len(tmins) else None,
                            precips[i] if i < len(precips) else None,
                            et0s[i] if i < len(et0s) else None,
                            sm_s[i] if i < len(sm_s) else None,
                            sm_r[i] if i < len(sm_r) else None,
                        )
                    )
                if rows:
                    conn = get_db()
                    try:
                        conn.executemany(
                            """
                            INSERT OR REPLACE INTO historical_daily_climate (
                                date, station_id, tmax, tmin, precip, et0,
                                soil_moisture_surface, soil_moisture_root
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            rows,
                        )
                        conn.commit()
                    finally:
                        conn.close()
            except Exception as e:
                logger.warning("Multi-year archive climate fetch failed: %s", e)

        conn = get_db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT date, tmax, tmin, precip, et0,
                       soil_moisture_surface, soil_moisture_root
                FROM historical_daily_climate
                WHERE station_id = ? AND date >= ? AND date <= ?
                ORDER BY date ASC
                """,
                (station_id, start_dt.isoformat(), end_dt.isoformat()),
            )
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

    @staticmethod
    def _aggregate_hourly_soil_by_day(hourly: dict) -> Dict[str, dict]:
        times = hourly.get("time", [])
        soil_t = (
            hourly.get("soil_temperature_0_to_7cm")
            or hourly.get("soil_temperature_6cm")
            or []
        )
        sm_s = (
            hourly.get("soil_moisture_0_to_7cm")
            or hourly.get("soil_moisture_3_to_9cm")
            or []
        )
        sm_r = (
            hourly.get("soil_moisture_28_to_100cm")
            or hourly.get("soil_moisture_27_to_81cm")
            or []
        )

        buckets: Dict[str, dict] = {}
        for i, ts in enumerate(times):
            day = ts[:10]
            b = buckets.setdefault(day, {"st": [], "ss": [], "sr": []})
            if i < len(soil_t) and soil_t[i] is not None:
                b["st"].append(soil_t[i])
            if i < len(sm_s) and sm_s[i] is not None:
                b["ss"].append(sm_s[i])
            if i < len(sm_r) and sm_r[i] is not None:
                b["sr"].append(sm_r[i])

        out: Dict[str, dict] = {}
        for day, b in buckets.items():
            out[day] = {
                "soil_temp_mean": sum(b["st"]) / len(b["st"]) if b["st"] else None,
                "sm_surface": sum(b["ss"]) / len(b["ss"]) if b["ss"] else None,
                "sm_root": sum(b["sr"]) / len(b["sr"]) if b["sr"] else None,
            }
        return out

    def fetch_weather(
        self, lat: float, lon: float, target_date: Optional[str] = None
    ) -> EnvironmentalData:
        try:
            station = self.find_closest_station(lat, lon)
            station_name = station["name"] if station else "Unknown"
            station_id = station["id"] if station else "unknown_loc"

            today_str = datetime.now().strftime("%Y-%m-%d")
            effective_date = target_date or today_str

            # Always ensure complete Jan 1 -> effective_date YTD daily GDD in SQLite
            self.ensure_ytd_daily_data(lat, lon, station_id, effective_date)

            if target_date:
                t_date = datetime.strptime(target_date, "%Y-%m-%d")
                # Fetch 14 days of hourly data for disease LWD/Smith-Kerns/Mills models
                hourly_start = (t_date - timedelta(days=14)).strftime("%Y-%m-%d")
                # Fetch 65 days of daily data for 30d/60d water balance (P - ET0)
                daily_start = (t_date - timedelta(days=65)).strftime("%Y-%m-%d")

                params_hourly = {
                    "latitude": lat,
                    "longitude": lon,
                    "start_date": hourly_start,
                    "end_date": target_date,
                    "hourly": (
                        "temperature_2m,relative_humidity_2m,dew_point_2m,rain,"
                        "wind_speed_10m,cloud_cover,et0_fao_evapotranspiration,"
                        "soil_temperature_0_to_7cm,soil_moisture_0_to_7cm,"
                        "soil_moisture_7_to_28cm,soil_moisture_28_to_100cm"
                    ),
                    "temperature_unit": "fahrenheit",
                    "wind_speed_unit": "mph",
                    "precipitation_unit": "inch",
                    "timezone": "America/New_York",
                }
                resp_h = requests.get(self.archive_url, params=params_hourly, timeout=20)
                resp_h.raise_for_status()
                hourly = resp_h.json().get("hourly", {})

                params_daily = {
                    "latitude": lat,
                    "longitude": lon,
                    "start_date": daily_start,
                    "end_date": target_date,
                    "daily": (
                        "temperature_2m_max,temperature_2m_min,precipitation_sum,"
                        "et0_fao_evapotranspiration,soil_moisture_0_to_7cm_mean,"
                        "soil_moisture_28_to_100cm_mean"
                    ),
                    "temperature_unit": "fahrenheit",
                    "precipitation_unit": "inch",
                    "timezone": "America/New_York",
                }
                resp_d = requests.get(self.archive_url, params=params_daily, timeout=20)
                resp_d.raise_for_status()
                daily = resp_d.json().get("daily", {})
                current = {}
            else:
                params = {
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
                    "hourly": (
                        "temperature_2m,relative_humidity_2m,dew_point_2m,rain,"
                        "wind_speed_10m,cloud_cover,et0_fao_evapotranspiration,"
                        "soil_temperature_6cm,soil_moisture_3_to_9cm,"
                        "soil_moisture_9_to_27cm,soil_moisture_27_to_81cm"
                    ),
                    "daily": (
                        "temperature_2m_max,temperature_2m_min,precipitation_sum,"
                        "et0_fao_evapotranspiration"
                    ),
                    "temperature_unit": "fahrenheit",
                    "wind_speed_unit": "mph",
                    "precipitation_unit": "inch",
                    "timezone": "America/New_York",
                    "past_days": 62,
                    "forecast_days": 3,
                }
                resp = requests.get(self.base_url, params=params, timeout=20)
                resp.raise_for_status()
                data = resp.json()
                hourly = data.get("hourly", {})
                daily = data.get("daily", {})
                current = data.get("current", {})

            keep_history = bool(target_date)
            hourly_soil_by_day = self._aggregate_hourly_soil_by_day(hourly)

            if hourly:
                self._store_weather_data(station_id, hourly, keep_history=keep_history)
            if daily:
                self._store_daily_data(station_id, daily, hourly_soil_by_day)

            # Filter daily series up to effective_date (exclude future forecast days from 30d/60d totals)
            d_times = daily.get("time", [])
            d_precips = daily.get("precipitation_sum", [])
            d_et0s = daily.get("et0_fao_evapotranspiration", [])
            d_tmax = daily.get("temperature_2m_max", [])
            d_tmin = daily.get("temperature_2m_min", [])

            past_indices = [i for i, d in enumerate(d_times) if d <= effective_date]
            idx_60 = past_indices[-60:] if len(past_indices) > 60 else past_indices
            idx_30 = past_indices[-30:] if len(past_indices) > 30 else past_indices

            precip_60d = sum(
                d_precips[i] for i in idx_60 if i < len(d_precips) and d_precips[i] is not None
            )
            precip_30d = sum(
                d_precips[i] for i in idx_30 if i < len(d_precips) and d_precips[i] is not None
            )
            et0_60d = sum(
                d_et0s[i] for i in idx_60 if i < len(d_et0s) and d_et0s[i] is not None
            )
            et0_30d = sum(
                d_et0s[i] for i in idx_30 if i < len(d_et0s) and d_et0s[i] is not None
            )
            wb_60d = round(precip_60d - et0_60d, 2)
            wb_30d = round(precip_30d - et0_30d, 2)

            # Current / target-date conditions
            if target_date:
                valid_t = [t for t in hourly.get("temperature_2m", [])[-24:] if t is not None]
                valid_rh = [
                    r for r in (hourly.get("relative_humidity_2m") or [])[-24:] if r is not None
                ]
                valid_w = [
                    w for w in (hourly.get("wind_speed_10m") or [])[-24:] if w is not None
                ]
                curr_temp = sum(valid_t) / len(valid_t) if valid_t else 0.0
                curr_humid = sum(valid_rh) / len(valid_rh) if valid_rh else 50.0
                curr_wind = max(valid_w) if valid_w else 0.0
            else:
                curr_temp = current.get("temperature_2m", 0.0) or 0.0
                curr_humid = current.get("relative_humidity_2m", 50.0) or 50.0
                curr_wind = current.get("wind_speed_10m", 0.0) or 0.0

            # Latest soil metrics (up to effective_date)
            soil_info = hourly_soil_by_day.get(effective_date)
            if not soil_info and hourly_soil_by_day:
                valid_days = [d for d in sorted(hourly_soil_by_day.keys()) if d <= effective_date]
                if valid_days:
                    soil_info = hourly_soil_by_day[valid_days[-1]]
            soil_info = soil_info or {}

            valid_hi = [d_tmax[i] for i in idx_30 if i < len(d_tmax) and d_tmax[i] is not None]
            valid_lo = [d_tmin[i] for i in idx_30 if i < len(d_tmin) and d_tmin[i] is not None]
            if valid_hi and valid_lo:
                forecast_summary = (
                    f"30d Range: Highs up to {max(valid_hi):.0f}°F, "
                    f"Lows to {min(valid_lo):.0f}°F | "
                    f"60d Water Balance (P-ET₀): {wb_60d:+.2f}\""
                )
            else:
                forecast_summary = "Data unavailable."

            return EnvironmentalData(
                recent_precipitation=round(precip_60d, 2),
                temperature=round(curr_temp, 1),
                humidity=round(curr_humid, 1),
                wind_speed=round(curr_wind, 1),
                forecast_short_term=forecast_summary,
                forecast_long_term="Historical Simulation" if target_date else "Live + 60d Balance",
                drought_index=wb_60d,
                forecast_description=f"Station: {station_name} | Date: {effective_date}",
                precip_30d=round(precip_30d, 2),
                et0_30d=round(et0_30d, 2),
                et0_60d=round(et0_60d, 2),
                water_balance_30d=wb_30d,
                water_balance_60d=wb_60d,
                soil_moisture_surface=round(soil_info["sm_surface"], 3)
                if soil_info.get("sm_surface") is not None
                else None,
                soil_moisture_root=round(soil_info["sm_root"], 3)
                if soil_info.get("sm_root") is not None
                else None,
                soil_temp_2in=round(soil_info["soil_temp_mean"], 1)
                if soil_info.get("soil_temp_mean") is not None
                else None,
                station_id=station_id,
                target_date=effective_date,
            )

        except Exception as e:
            logger.exception("Error fetching weather: %s", e)
            return EnvironmentalData(0, 0, 0, 0, "Error", "Error", 0, "Error")
