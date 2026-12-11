"""
Multi-Year Biocontrol & Population Carryover Engine.

Captures sporadic outbreak dynamics that single-season GDD models miss:
  1. Spongy Moth (Lymantria dispar) multi-year Entomophaga maimaiga escape tracker:
     - Tracks May–June cumulative rainfall and wet days over the prior 3 years + current spring.
     - 2+ consecutive dry springs (e.g. 2015–2016 in eastern CT → 2017 outbreak) suppress the
       introduced soil fungus E. maimaiga, triggering an Outbreak Escape Watch.
     - Heavy spring rain (>= 7.9" & >= 12 wet days) triggers fungal epizootic collapse.
  2. Bagworm & Hemlock Woolly Adelgid multi-year winter cold-mortality carryover:
     - Tracks Dec–Mar minimum temperatures over the last 3 winters.
     - Consecutive mild winters allow population build-up; severe cold snaps cause crash.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from .database import get_db
from .weather_service import WeatherService

# May-June rainfall / wet-day thresholds for E. maimaiga in Southern New England
# Per CT CAES (Weseloh & Andreadis) & Hajek: BOTH full May-Jun rainfall AND May-specific
# moisture (primary resting-spore germination during 1st-3rd instars) govern suppression.
DRY_SPRING_RAIN_IN = 6.2     # Below ~6.2" May-Jun total (or <= 9 wet days >= 0.1") suppresses E. maimaiga
DRY_SPRING_WET_DAYS = 9
DRY_MAY_RAIN_IN = 2.0        # Bone-dry May (e.g. May 2015 in CT: 1.03", 3 wet days) prevents primary germination
DRY_MAY_WET_DAYS = 5
WET_EPIZOOTIC_RAIN_IN = 7.9  # Hajek / Weseloh & Andreadis (~200 mm)
WET_EPIZOOTIC_DAYS = 12


def _ensure_multiyear_climate(
    lat: float,
    lon: float,
    station_id: str,
    target_date: str,
    years: int = 4,
) -> List[dict]:
    ws = WeatherService()
    return ws.fetch_multiyear_climate(
        lat, lon, station_id, end_date=target_date, years=years
    )


def _spring_rain_stats(station_id: Optional[str], year: int, cutoff_date: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Returns May 1 – Jun 30 rainfall total, wet days (>=0.1\"), and day coverage for `year`."""
    start_str = f"{year}-05-01"
    end_str = f"{year}-06-30"
    if cutoff_date and cutoff_date < start_str:
        return None
    if cutoff_date and cutoff_date < end_str:
        end_str = cutoff_date

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT date, MAX(precip) AS p
            FROM (
                SELECT date, precip FROM historical_daily_climate
                WHERE date >= ? AND date <= ? AND (station_id = ? OR ? IS NULL)
                UNION ALL
                SELECT date, rainfall_total AS precip FROM daily_summary
                WHERE date >= ? AND date <= ? AND (station_id = ? OR ? IS NULL)
            )
            GROUP BY date
            """,
            (start_str, end_str, station_id, station_id, start_str, end_str, station_id, station_id),
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    if len(rows) < 15:
        return None

    total_rain = sum(float(r["p"] or 0.0) for r in rows)
    wet_days = sum(1 for r in rows if (r["p"] or 0.0) >= 0.1)

    may_rows = [r for r in rows if str(r["date"]).startswith(f"{year}-05-")]
    may_rain = sum(float(r["p"] or 0.0) for r in may_rows)
    may_wet_days = sum(1 for r in may_rows if (r["p"] or 0.0) >= 0.1)
    dry_may = len(may_rows) >= 25 and (
        may_rain < DRY_MAY_RAIN_IN or may_wet_days <= DRY_MAY_WET_DAYS
    )

    is_full = len(rows) >= 55
    is_dry = is_full and (
        total_rain < DRY_SPRING_RAIN_IN
        or wet_days <= DRY_SPRING_WET_DAYS
        or dry_may
    )
    is_epizootic = (
        not dry_may
        and total_rain >= WET_EPIZOOTIC_RAIN_IN
        and wet_days >= WET_EPIZOOTIC_DAYS
    )

    return {
        "year": year,
        "days": len(rows),
        "rain_in": round(total_rain, 2),
        "wet_days": wet_days,
        "may_rain_in": round(may_rain, 2),
        "may_wet_days": may_wet_days,
        "is_full": is_full,
        "classification": (
            "Epizootic Wet"
            if is_epizootic
            else "Dry May (Failed Spore Launch)"
            if (is_dry and dry_may and total_rain >= DRY_SPRING_RAIN_IN)
            else "Dry (Suppressed Fungus)"
            if is_dry
            else "Normal"
        ),
    }


def _winter_min_stats(station_id: Optional[str], year: int) -> Optional[Dict[str, Any]]:
    """Returns lowest Tmin recorded between Dec 1 of (year-1) and Mar 15 of `year`."""
    start_str = f"{year - 1}-12-01"
    end_str = f"{year}-03-15"
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT MIN(tmin) AS min_t, COUNT(DISTINCT date) AS days
            FROM (
                SELECT date, tmin FROM historical_daily_climate
                WHERE date >= ? AND date <= ? AND (station_id = ? OR ? IS NULL)
                UNION ALL
                SELECT date, tmin FROM daily_summary
                WHERE date >= ? AND date <= ? AND (station_id = ? OR ? IS NULL)
            )
            WHERE tmin IS NOT NULL
            """,
            (start_str, end_str, station_id, station_id, start_str, end_str, station_id, station_id),
        )
        row = cur.fetchone()
    finally:
        conn.close()

    if not row or row["min_t"] is None or (row["days"] or 0) < 30:
        return None
    return {"winter_year": year, "tmin_f": round(float(row["min_t"]), 1), "days": int(row["days"])}


def evaluate_spongy_moth_outbreak_memory(
    lat: float,
    lon: float,
    station_id: Optional[str],
    target_date: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Evaluates multi-year Entomophaga maimaiga fungal suppression vs. outbreak escape
    for Spongy Moth over the prior 3 springs + current spring.
    """
    eff_date = target_date or datetime.now().strftime("%Y-%m-%d")
    year = int(eff_date[:4])
    if station_id:
        _ensure_multiyear_climate(lat, lon, station_id, eff_date, years=4)

    prior_springs = []
    for y in (year - 3, year - 2, year - 1):
        st = _spring_rain_stats(station_id, y)
        if st:
            prior_springs.append(st)

    current_spring = _spring_rain_stats(station_id, year, cutoff_date=eff_date)

    # Count consecutive dry prior springs ending in (year - 1)
    consec_dry_prior = 0
    for st in reversed(prior_springs):
        if st["classification"].startswith("Dry"):
            consec_dry_prior += 1
        else:
            break

    last_prior = prior_springs[-1] if prior_springs else None
    cur_epizootic = bool(
        current_spring and current_spring["classification"] == "Epizootic Wet"
    )
    prior_epizootic = bool(
        last_prior and last_prior["classification"] == "Epizootic Wet"
    )

    if cur_epizootic:
        status = "SUPPRESSED"
        summary = (
            f"Biocontrol Suppressed — {year} May–Jun rain ({current_spring['rain_in']:.1f}\", "
            f"{current_spring['wet_days']} wet days) favors Entomophaga maimaiga fungal crash"
        )
    elif consec_dry_prior >= 2:
        yrs = " & ".join(str(st["year"]) for st in prior_springs[-consec_dry_prior:])
        status = "OUTBREAK_WATCH"
        summary = (
            f"OUTBREAK ESCAPE WATCH — {consec_dry_prior} consecutive dry springs ({yrs}) "
            f"suppressed E. maimaiga fungus; elevated regional defoliation risk if egg masses present"
        )
    elif consec_dry_prior == 1:
        status = "ELEVATED"
        summary = (
            f"Building Potential — prior dry spring ({last_prior['year']}: {last_prior['rain_in']:.1f}\" May–Jun) "
            f"weakened E. maimaiga suppression"
        )
    elif prior_epizootic:
        status = "SUPPRESSED"
        summary = (
            f"Low Carryover — wet {last_prior['year']} spring ({last_prior['rain_in']:.1f}\") "
            f"promoted E. maimaiga fungal suppression"
        )
    else:
        status = "NORMAL"
        summary = "Normal multi-year E. maimaiga biocontrol baseline"

    return {
        "pest_id": "spongy_moth",
        "status": status,
        "consecutive_dry_springs": consec_dry_prior,
        "summary": summary,
        "prior_springs": prior_springs,
        "current_spring": current_spring,
    }


def evaluate_winter_carryover(
    pest_id: str,
    lat: float,
    lon: float,
    station_id: Optional[str],
    target_date: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Evaluates multi-year winter survival carryover for cold-limited CT pests
    (Bagworm LT50 <= 0°F / mild > 7°F; HWA lethal <= -5°F / mild > 0°F).
    """
    eff_date = target_date or datetime.now().strftime("%Y-%m-%d")
    year = int(eff_date[:4])
    if station_id:
        _ensure_multiyear_climate(lat, lon, station_id, eff_date, years=3)

    if pest_id == "bagworm":
        lethal_f, mild_f = 0.0, 7.0
    elif pest_id == "hemlock_woolly_adelgid":
        lethal_f, mild_f = -5.0, 0.0
    else:
        return {"pest_id": pest_id, "status": "NORMAL", "summary": "", "winters": []}

    winters = []
    for y in (year - 2, year - 1, year):
        st = _winter_min_stats(station_id, y)
        if st:
            winters.append(st)

    if not winters:
        return {"pest_id": pest_id, "status": "NORMAL", "summary": "Insufficient winter history", "winters": []}

    latest = winters[-1]
    consec_mild = 0
    for w in reversed(winters):
        if w["tmin_f"] > mild_f:
            consec_mild += 1
        else:
            break

    if latest["tmin_f"] <= lethal_f:
        status = "SUPPRESSED"
        summary = (
            f"Winter Cold Crash — {latest['winter_year']} winter low ({latest['tmin_f']:.0f}°F ≤ {lethal_f:.0f}°F) "
            f"heavily suppressed overwintering survival"
        )
    elif consec_mild >= 2:
        status = "ELEVATED"
        summary = (
            f"Mild-Winter Build-Up — {consec_mild} consecutive mild winters "
            f"(latest low {latest['tmin_f']:.0f}°F > {mild_f:.0f}°F) favored population expansion"
        )
    else:
        status = "NORMAL"
        summary = f"Normal winter survival carryover (latest winter low {latest['tmin_f']:.0f}°F)"

    return {
        "pest_id": pest_id,
        "status": status,
        "consecutive_mild_winters": consec_mild,
        "summary": summary,
        "winters": winters,
    }


def get_all_biocontrol_carryover(
    lat: float,
    lon: float,
    station_id: Optional[str],
    target_date: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    """Returns multi-year carryover assessments keyed by pest_id."""
    return {
        "spongy_moth": evaluate_spongy_moth_outbreak_memory(lat, lon, station_id, target_date),
        "bagworm": evaluate_winter_carryover("bagworm", lat, lon, station_id, target_date),
        "hemlock_woolly_adelgid": evaluate_winter_carryover(
            "hemlock_woolly_adelgid", lat, lon, station_id, target_date
        ),
    }
