import math
from datetime import datetime
from typing import Optional, Tuple

from ..database import get_db


def _end_ts(target_date: Optional[str]) -> Optional[str]:
    if not target_date:
        return None
    return target_date if "T" in target_date else f"{target_date}T23:59"


def _fetch_hourly(
    station_id: Optional[str], target_date: Optional[str], limit: int
) -> list:
    end_ts = _end_ts(target_date)
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT timestamp, temp, rh, dew_point, rainfall, leaf_wetness,
                   wind_speed, soil_temp_0_7, soil_moisture_0_7
            FROM weather_hourly
            WHERE (station_id = ? OR ? IS NULL)
              AND (timestamp <= ? OR ? IS NULL)
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (station_id, station_id, end_ts, end_ts, limit),
        )
        return cursor.fetchall()
    finally:
        conn.close()


# --- 1. Dollar Spot: True Published Smith-Kerns (2018) Logistic Regression ---


def smith_kerns_probability(mean_temp_f: float, mean_rh: float) -> float:
    """
    Published UW-Madison / NCSU Smith-Kerns (2018) Dollar Spot logistic model.
    Expects 5-day moving average air temperature (converted internally to °C)
    and 5-day moving average relative humidity (%).
    Equation: logit = -11.4041 + 0.0894 * MEANRH + 0.1932 * MEANAT_C
    """
    mean_temp_c = (mean_temp_f - 32.0) * 5.0 / 9.0
    logit = -11.4041 + (0.0894 * mean_rh) + (0.1932 * mean_temp_c)
    # Clamp exponent for numerical safety
    logit = max(-30.0, min(30.0, logit))
    return (1.0 / (1.0 + math.exp(-logit))) * 100.0


def dollar_spot_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    rows = _fetch_hourly(station_id, target_date, limit=120)
    if len(rows) < 24:
        return 0, "Insufficient weather data"

    temps = [r["temp"] for r in rows if r["temp"] is not None]
    rhs = [r["rh"] for r in rows if r["rh"] is not None]
    if not temps or not rhs:
        return 0, "Insufficient weather data"

    mean_temp = sum(temps) / len(temps)
    mean_rh = sum(rhs) / len(rhs)

    # Published biological activity boundaries: 10°C (50°F) to 35°C (95°F)
    if mean_temp < 50.0:
        return 1, f"Dormant — too cold for Clarireedia (5d mean {mean_temp:.1f}°F)"
    if mean_temp > 95.0:
        return 1, f"Heat-suppressed (5d mean {mean_temp:.1f}°F > 95°F)"

    prob = smith_kerns_probability(mean_temp, mean_rh)
    if prob >= 20.0:
        return (
            3,
            f"High Risk — Smith-Kerns {prob:.1f}% (≥20% spray trigger; 5d T={mean_temp:.1f}°F, RH={mean_rh:.0f}%)",
        )
    if prob >= 10.0:
        return (
            2,
            f"Moderate Risk — Smith-Kerns {prob:.1f}% (5d T={mean_temp:.1f}°F, RH={mean_rh:.0f}%)",
        )
    return (
        1,
        f"Low Risk — Smith-Kerns {prob:.1f}% (5d T={mean_temp:.1f}°F, RH={mean_rh:.0f}%)",
    )


# --- 2. Brown Patch: Nighttime Fidanza et al. (1996) Model ---


def brown_patch_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """
    Fidanza et al. (1996) inspired nighttime environmental warning model for
    Rhizoctonia solani on cool-season turfgrass (48h window = 2 nights).
    Evaluates nighttime hours (20:00–07:59): night Tmin, continuous LWD, RH>=90%,
    and rain/dew moisture instead of daytime-diluted 48h mean RH.
    """
    rows = _fetch_hourly(station_id, target_date, limit=48)
    if len(rows) < 24:
        return 0, "Insufficient weather data"

    ordered = sorted(rows, key=lambda r: r["timestamp"])

    # Partition into two 24-hour night cycles (Night 1 = older 24h, Night 2 = latest 24h)
    cycles = [ordered[: len(ordered) // 2], ordered[len(ordered) // 2 :]]
    severe_nights = 0
    mod_nights = 0
    last_summary = ""

    for cycle in cycles:
        night_rows = []
        for r in cycle:
            try:
                hr = int(r["timestamp"][11:13])
            except Exception:
                continue
            if hr >= 20 or hr <= 7:
                night_rows.append(r)

        if not night_rows:
            continue

        n_temps = [r["temp"] for r in night_rows if r["temp"] is not None]
        n_rhs = [r["rh"] for r in night_rows if r["rh"] is not None]
        if not n_temps or not n_rhs:
            continue

        night_tmin = min(n_temps)
        night_mean = sum(n_temps) / len(n_temps)
        high_rh_hrs = sum(1 for rh in n_rhs if rh >= 90.0)
        rain_24h = sum(r["rainfall"] or 0.0 for r in cycle)

        # Max continuous leaf wetness across the 24h cycle
        max_lwd = 0
        cur_lwd = 0
        for r in cycle:
            is_wet = (r["leaf_wetness"] or 0.0) > 0.5 or (r["rh"] is not None and r["rh"] >= 90.0)
            if is_wet:
                cur_lwd += 1
                max_lwd = max(max_lwd, cur_lwd)
            else:
                cur_lwd = 0

        last_summary = (
            f"Night Tmin={night_tmin:.0f}°F, LWD={max_lwd}h, RH≥90%={high_rh_hrs}h"
        )

        # Fidanza thresholds: night Tmin >= 68°F + LWD >= 10h + high night RH/rain
        if night_tmin >= 68.0 and max_lwd >= 10 and (high_rh_hrs >= 6 or rain_24h >= 0.1):
            severe_nights += 1
        elif (
            (night_tmin >= 60.0 and night_mean >= 65.0 and max_lwd >= 10)
            or (night_tmin >= 66.0 and max_lwd >= 8)
        ):
            mod_nights += 1

    if severe_nights >= 2 or (severe_nights >= 1 and mod_nights >= 1):
        return 3, f"High Brown Patch risk — consecutive warm, wet nights ({last_summary})"
    if severe_nights == 1 or mod_nights >= 1:
        return 2, f"Moderate Brown Patch pressure ({last_summary})"
    return 1, f"Low Brown Patch risk ({last_summary})"


# --- 3. Red Thread (Southern CT Calibrated) ---


def red_thread_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """
    Laetisaria fuciformis risk calibrated for coastal/southern CT cool-season turf:
    Active 40-80°F, optimal 60-75°F with prolonged leaf wetness (>=10-14h/day or
    sustained RH>=85%) over 72h. Slows sharply >80°F; severe mainly on low-N turf.
    """
    rows = _fetch_hourly(station_id, target_date, limit=72)
    if len(rows) < 24:
        return 0, "Insufficient weather data"

    temps = [r["temp"] for r in rows if r["temp"] is not None]
    if not temps:
        return 0, "Insufficient weather data"

    avg_temp = sum(temps) / len(temps)
    max_temp = max(temps)

    # Optimal wet hours (60-75°F) vs active wet hours (42-80°F)
    opt_wet_hrs = 0
    active_wet_hrs = 0
    for r in rows:
        t = r["temp"]
        if t is None:
            continue
        is_wet = (
            (r["leaf_wetness"] or 0.0) > 0.5
            or (r["rh"] is not None and r["rh"] >= 85.0)
            or (r["rainfall"] or 0.0) > 0.0
        )
        if not is_wet:
            continue
        if 60.0 <= t <= 75.0:
            opt_wet_hrs += 1
            active_wet_hrs += 1
        elif 42.0 <= t <= 80.0:
            active_wet_hrs += 1

    if avg_temp < 42.0:
        return 1, f"Too cold for Red Thread (3d avg {avg_temp:.0f}°F)"
    if avg_temp > 80.0:
        return 1, f"Heat-suppressed Red Thread (3d avg {avg_temp:.0f}°F > 80°F)"

    if (opt_wet_hrs >= 28 or active_wet_hrs >= 40) and max_temp < 85.0:
        return (
            3,
            f"High Red Thread risk ({active_wet_hrs}h wet/72h, 3d avg {avg_temp:.0f}°F; apply light N on slow-growing turf)",
        )
    if active_wet_hrs >= 20 or opt_wet_hrs >= 14:
        return (
            2,
            f"Moderate Red Thread pressure ({active_wet_hrs}h wet/72h, 3d avg {avg_temp:.0f}°F)",
        )
    return 1, f"Low Red Thread risk ({active_wet_hrs}h wet/72h, 3d avg {avg_temp:.0f}°F)"


# --- 4. Summer Patch (Real Soil Temp 65°F Trigger + Summer Heat Symptom Mode) ---


def summer_patch_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """
    Magnaporthiopsis poae dual-stage model:
      - Stage 1 (Preventive Infection Trigger, Apr-Jul): 5-day mean 2" soil temp
        reaches 65°F (actual fungicide application trigger for KBG/Poa/fine fescue).
      - Stage 2 (Symptom Expression, Jul-Sep): sustained air heat (>85°F) + dry soil
        after root infection.
    """
    rows = _fetch_hourly(station_id, target_date, limit=120)
    if len(rows) < 24:
        return 0, "Insufficient weather data"

    month = 7
    if target_date:
        try:
            month = datetime.strptime(target_date[:10], "%Y-%m-%d").month
        except Exception:
            pass
    else:
        month = datetime.now().month

    soil_temps = [r["soil_temp_0_7"] for r in rows if r["soil_temp_0_7"] is not None]
    air_temps = [r["temp"] for r in rows if r["temp"] is not None]
    sm_vals = [r["soil_moisture_0_7"] for r in rows if r["soil_moisture_0_7"] is not None]

    mean_soil_t = sum(soil_temps) / len(soil_temps) if soil_temps else None
    mean_air_t = sum(air_temps) / len(air_temps) if air_temps else 0.0
    mean_sm = sum(sm_vals) / len(sm_vals) if sm_vals else None

    # Spring / Early-Summer Preventive Soil-Temp Window (Apr-Jun)
    if month in (4, 5, 6) and mean_soil_t is not None:
        if 64.5 <= mean_soil_t <= 75.0:
            return (
                3,
                f"Preventive Infection Trigger — 5d soil temp {mean_soil_t:.1f}°F (≥65°F threshold for fungicide timing)",
            )
        if 60.0 <= mean_soil_t < 64.5:
            return (
                2,
                f"Approaching 65°F soil threshold (5d soil temp {mean_soil_t:.1f}°F)",
            )
        if mean_soil_t > 75.0:
            return (
                2,
                f"Past initial 65°F trigger — active root colonization (5d soil temp {mean_soil_t:.1f}°F)",
            )
        return 1, f"Soil too cool for Summer Patch infection (5d soil temp {mean_soil_t:.1f}°F)"

    # Mid/Late Summer Symptom Expression (Jul-Sep)
    if month in (7, 8, 9):
        hrs_85 = sum(1 for t in air_temps if t >= 85.0)
        soil_info = f", soil {mean_soil_t:.0f}°F" if mean_soil_t is not None else ""
        dry_stress = mean_sm is not None and mean_sm < 0.18
        if (hrs_85 >= 24 and mean_air_t >= 78.0) or (mean_soil_t is not None and mean_soil_t >= 76.0 and dry_stress):
            return (
                3,
                f"High Summer Patch symptom expression ({hrs_85}h ≥85°F{soil_info}; relieve heat/drought stress)",
            )
        if hrs_85 >= 10 or (mean_soil_t is not None and mean_soil_t >= 70.0):
            return (
                2,
                f"Moderate Summer Patch pressure (5d air {mean_air_t:.0f}°F{soil_info})",
            )
        return 1, f"Low Summer Patch pressure (5d air {mean_air_t:.0f}°F{soil_info})"

    return 1, f"Off-season / dormant for Summer Patch (5d air {mean_air_t:.0f}°F)"


# --- 5. Powdery Mildew (Humid + Moderate Temp + Low Rain) ---


def powdery_mildew_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """
    Powdery mildew thrives in warm/mild humid air (65-82°F, RH >= 70%) WITHOUT
    heavy free rain (heavy rainfall washes off conidia and inhibits germination).
    """
    rows = _fetch_hourly(station_id, target_date, limit=48)
    if len(rows) < 24:
        return 0, "Insufficient weather data"

    month = datetime.now().month
    if target_date:
        try:
            month = datetime.strptime(target_date[:10], "%Y-%m-%d").month
        except Exception:
            pass
    if month < 5 or month > 10:
        return 1, "Off-season (foliage dormant)"

    rain_48h = sum(r["rainfall"] or 0.0 for r in rows)
    favorable_hours = sum(
        1
        for r in rows
        if r["temp"] is not None
        and r["rh"] is not None
        and 65.0 <= r["temp"] <= 82.0
        and r["rh"] >= 70.0
        and (r["rainfall"] or 0.0) < 0.05
    )

    if rain_48h >= 0.75:
        return 1, f"Suppressed by heavy rain wash-off ({rain_48h:.2f}\" / 48h)"
    if favorable_hours >= 22:
        return 3, f"High Powdery Mildew risk ({favorable_hours}h warm/humid dry-leaf hours)"
    if favorable_hours >= 12:
        return 2, f"Moderate Powdery Mildew pressure ({favorable_hours}h favorable)"
    return 1, f"Low Powdery Mildew pressure ({favorable_hours}h favorable)"


# Legacy aliases retained for backward compatibility with older scripts
def scab_risk(station_id=None, target_date=None):
    from .ornamental_diseases import apple_scab_risk

    return apple_scab_risk(station_id=station_id, target_date=target_date)


def rust_risk(station_id=None, target_date=None):
    from .ornamental_diseases import cedar_apple_rust_risk

    return cedar_apple_rust_risk(station_id=station_id, target_date=target_date)
