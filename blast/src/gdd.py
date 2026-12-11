import json
import math
from datetime import datetime
from pathlib import Path
from typing import Optional

from .database import get_db

ALLOWED_GDD_BASES = (32, 50, 55)


def calc_degree_day_simple(tmax: float, tmin: float, base: float) -> float:
    """Simple average GDD: max(0, (Tmax + Tmin)/2 - base)."""
    if tmax is None or tmin is None:
        return 0.0
    avg = (tmax + tmin) / 2.0
    return max(0.0, avg - base)


def _sine_area_above(tmax: float, tmin: float, thresh: float) -> float:
    """Exact area under a single-sine daily temperature curve above `thresh`."""
    if tmax <= thresh:
        return 0.0
    if tmin >= thresh:
        return ((tmax + tmin) / 2.0) - thresh
    amp = (tmax - tmin) / 2.0
    mean = (tmax + tmin) / 2.0
    if amp <= 0.0:
        return max(0.0, mean - thresh)
    ratio = max(-1.0, min(1.0, (thresh - mean) / amp))
    theta = math.asin(ratio)
    return (1.0 / math.pi) * (
        (mean - thresh) * (math.pi / 2.0 - theta) + amp * math.cos(theta)
    )


def calc_degree_day_sine(
    tmax: float,
    tmin: float,
    base: float,
    upper: Optional[float] = None,
) -> float:
    """
    Baskerville-Emin (1969) single-sine Growing Degree Day calculation with
    optional horizontal upper developmental cutoff.
    Matches Cornell NEWA / MSU GDD Tracker conventions far better than simple
    average during March-May days where Tmin < base < Tmax.
    """
    if tmax is None or tmin is None:
        return 0.0
    if tmax < tmin:
        tmax, tmin = tmin, tmax
    dd = _sine_area_above(tmax, tmin, base)
    if upper is not None and upper > base:
        dd -= _sine_area_above(tmax, tmin, upper)
    return max(0.0, dd)


def update_daily_gdd(station_id: Optional[str] = None) -> None:
    """
    Aggregates hourly data into daily summaries and calculates single-sine GDD.
    Preserves existing daily_summary rows (e.g., YTD Archive rows) while updating
    dates present in weather_hourly.
    """
    conn = get_db()
    try:
        cursor = conn.cursor()
        query = """
            SELECT
                substr(timestamp, 1, 10) AS date,
                station_id,
                MAX(temp) AS tmax,
                MIN(temp) AS tmin,
                SUM(COALESCE(rainfall, 0.0)) AS rain_total,
                SUM(COALESCE(et0, 0.0)) AS et0_total,
                AVG(soil_temp_0_7) AS soil_temp_mean,
                AVG(soil_moisture_0_7) AS sm_surface,
                AVG(soil_moisture_28_100) AS sm_root
            FROM weather_hourly
            WHERE station_id = ? OR ? IS NULL
            GROUP BY date, station_id
        """
        cursor.execute(query, (station_id, station_id))
        rows = cursor.fetchall()

        records = []
        for row in rows:
            tmax = row["tmax"]
            tmin = row["tmin"]
            if tmax is None or tmin is None:
                continue

            gdd_50 = calc_degree_day_sine(tmax, tmin, 50.0)
            gdd_32 = calc_degree_day_sine(tmax, tmin, 32.0)
            gdd_55 = calc_degree_day_sine(tmax, tmin, 55.0)
            gdd_simple_50 = calc_degree_day_simple(tmax, tmin, 50.0)

            records.append(
                (
                    row["date"],
                    row["station_id"],
                    tmax,
                    tmin,
                    gdd_50,
                    gdd_32,
                    gdd_55,
                    gdd_simple_50,
                    row["rain_total"],
                    row["et0_total"],
                    row["soil_temp_mean"],
                    row["sm_surface"],
                    row["sm_root"],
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
    finally:
        conn.close()


def get_station_for_zip(zip_code: str) -> str:
    """Map zip code to CT reference weather station ID."""
    zip_to_station = {
        "06517": "hamden_ct",
        "06514": "hamden_ct",
        "06518": "hamden_ct",
        "06106": "windsor_ct",
        "06095": "windsor_ct",
        "06351": "griswold_ct",
        "06376": "griswold_ct",
        "06424": "hamden_ct",
        "06426": "griswold_ct",
    }
    return zip_to_station.get(zip_code, "hamden_ct")


def get_historical_gdd(station_id: str, date: str, base: int) -> Optional[float]:
    """Look up imported CAES historical GDD if available for an exact date."""
    try:
        data_path = Path(__file__).parent.parent / "data" / "gdd_historical.json"
        with open(data_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        station = data.get("stations", {}).get(station_id, {})
        historical = station.get("historical_gdd", {})
        if date in historical:
            return historical[date].get(f"base_{base}")
        return None
    except Exception:
        return None


def get_cumulative_gdd(
    base: int = 50,
    station_id: Optional[str] = None,
    start_date: Optional[str] = None,
    target_date: Optional[str] = None,
    use_historical_override: bool = False,
) -> float:
    """
    Returns YTD cumulative single-sine GDD for a given base temperature.
    Always scopes accumulation to the target calendar year (Jan 1 -> target_date)
    from `daily_summary`.
    """
    # SECURITY: Rule 1 allowlist validation before constructing column name.
    if base not in ALLOWED_GDD_BASES:
        raise ValueError(f"Unsupported GDD base: {base}")

    if use_historical_override and target_date and station_id:
        hist = get_historical_gdd(station_id, target_date, base)
        if hist is not None:
            return float(hist)

    if target_date:
        t_year = datetime.strptime(target_date, "%Y-%m-%d").year
        effective_end = target_date
    else:
        now = datetime.now()
        t_year = now.year
        effective_end = now.strftime("%Y-%m-%d")

    if start_date is None:
        start_date = f"{t_year}-01-01"

    col_name = f"gdd_base_{base}"

    conn = get_db()
    try:
        cursor = conn.cursor()
        query = f"""
            SELECT SUM({col_name}) AS total
            FROM daily_summary
            WHERE date >= ?
              AND date <= ?
              AND (station_id = ? OR ? IS NULL)
        """
        cursor.execute(query, (start_date, effective_end, station_id, station_id))
        row = cursor.fetchone()
        return float(row["total"]) if row and row["total"] is not None else 0.0
    finally:
        conn.close()
