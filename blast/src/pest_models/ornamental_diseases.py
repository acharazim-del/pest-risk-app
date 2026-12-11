from datetime import datetime
from typing import List, Optional, Tuple

from ..database import get_db
from ..gdd import get_cumulative_gdd


def _end_ts(target_date: Optional[str]) -> Optional[str]:
    if not target_date:
        return None
    return target_date if "T" in target_date else f"{target_date}T23:59"


def _month_day(target_date: Optional[str]) -> Tuple[int, int]:
    if target_date:
        try:
            dt = datetime.strptime(target_date[:10], "%Y-%m-%d")
            return dt.month, dt.day
        except Exception:
            pass
    now = datetime.now()
    return now.month, now.day


def _fetch_hourly(
    station_id: Optional[str], target_date: Optional[str], limit: int
) -> list:
    end_ts = _end_ts(target_date)
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT timestamp, temp, rh, dew_point, rainfall, leaf_wetness, wind_speed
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


def _extract_wet_events(
    ordered_rows: list, max_dry_bridge_hours: int = 0
) -> List[Tuple[int, float, float]]:
    """
    Groups hourly rows into wetness events, optionally bridging dry interruptions
    shorter than `max_dry_bridge_hours` (e.g., <8h for Modified Mills Apple Scab).
    Returns list of (wet_hours, avg_temp_during_wet_hours, rain_total_in_event).
    """
    events: List[Tuple[int, float, float]] = []
    wet_hrs = 0
    temp_sum = 0.0
    rain_sum = 0.0
    dry_streak = 0

    for r in ordered_rows:
        t = r["temp"]
        is_wet = (
            (r["leaf_wetness"] or 0.0) > 0.5
            or (r["rainfall"] or 0.0) > 0.0
            or (r["rh"] is not None and r["rh"] >= 90.0)
        )
        if is_wet and t is not None:
            wet_hrs += 1
            temp_sum += t
            rain_sum += r["rainfall"] or 0.0
            dry_streak = 0
        else:
            if wet_hrs > 0:
                dry_streak += 1
                if dry_streak > max_dry_bridge_hours:
                    events.append((wet_hrs, temp_sum / wet_hrs, rain_sum))
                    wet_hrs = 0
                    temp_sum = 0.0
                    rain_sum = 0.0
                    dry_streak = 0

    if wet_hrs > 0:
        events.append((wet_hrs, temp_sum / wet_hrs, rain_sum))
    return events


# --- 1. Apple Scab: Modified Mills Table (MacHardy & Gadoury 1989) + Season Gate ---


def apple_scab_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """
    Venturia inaequalis risk using Modified Mills Table with <8h dry-break bridging
    and spring primary ascospore season gating (Apr-Jun in CT).
    """
    month, _ = _month_day(target_date)
    if month < 4 or month > 7:
        return 1, "Off-season (primary ascospore discharge is Apr–Jun in CT)"

    rows = _fetch_hourly(station_id, target_date, limit=120)
    if len(rows) < 24:
        return 0, "Insufficient weather data"

    ordered = sorted(rows, key=lambda r: r["timestamp"])
    # Standard Modified Mills bridges dry gaps < 8 hours
    events = _extract_wet_events(ordered, max_dry_bridge_hours=7)

    risk_level = 1
    risk_msg = "Low Apple Scab risk"

    # Modified Mills (MacHardy & Gadoury) approximate light / mod / severe wet hours
    # (T_low, T_high, light_h, mod_h, severe_h)
    mills_table = [
        (61.0, 76.0, 6, 10, 16),
        (56.0, 61.0, 8, 12, 18),
        (50.0, 56.0, 10, 14, 22),
        (45.0, 50.0, 14, 20, 28),
        (38.0, 45.0, 22, 30, 42),
    ]

    for hours, avg_t, rain in events:
        if avg_t < 38.0 or avg_t > 78.0:
            continue
        ev_risk = 1
        for lo, hi, light_h, mod_h, sev_h in mills_table:
            if lo <= avg_t <= hi:
                if hours >= sev_h:
                    ev_risk = 3
                elif hours >= mod_h:
                    ev_risk = 2
                elif hours >= light_h and rain >= 0.05:
                    ev_risk = 2
                break

        # July is secondary/conidial maintenance only; cap at Moderate unless severe
        if month == 7 and ev_risk == 3:
            ev_risk = 2

        if ev_risk > risk_level:
            risk_level = ev_risk
            label = "Severe Scab infection likely" if ev_risk == 3 else "Scab infection probable"
            risk_msg = f"{label} (Mills: {hours}h wet @ {avg_t:.0f}°F, rain={rain:.2f}\")"

    return risk_level, risk_msg


# --- 2. Cedar-Apple Rust (Rainfall Gelatinization Trigger + Apr-Jun Window) ---


def cedar_apple_rust_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """
    Gymnosporangium juniperi-virginianae: telial galls on juniper require actual
    rainfall to gelatinize and discharge basidiospores during spring (Apr-Jun in CT).
    """
    month, _ = _month_day(target_date)
    if month < 4 or month > 6:
        return 1, "Off-season (telial spore release occurs Apr–Jun in CT)"

    rows = _fetch_hourly(station_id, target_date, limit=48)
    if len(rows) < 24:
        return 0, "Insufficient weather data"

    ordered = sorted(rows, key=lambda r: r["timestamp"])
    total_rain = sum(r["rainfall"] or 0.0 for r in ordered)
    if total_rain < 0.08:
        return 1, f"Insufficient rain ({total_rain:.2f}\") to gelatinize cedar galls"

    events = _extract_wet_events(ordered, max_dry_bridge_hours=2)
    best_risk = 1
    best_msg = f"Low Cedar-Apple Rust risk (rain={total_rain:.2f}\")"

    for hours, avg_t, rain in events:
        if rain < 0.05:
            continue
        ev_risk = 1
        # Aldwinckle / MacHardy curve: peak 56-64°F needs only 4-6h!
        if 55.0 <= avg_t <= 68.0:
            if hours >= 8:
                ev_risk = 3
            elif hours >= 4:
                ev_risk = 2
        elif (46.0 <= avg_t < 55.0) or (68.0 < avg_t <= 76.0):
            if hours >= 12:
                ev_risk = 3
            elif hours >= 7:
                ev_risk = 2

        if ev_risk > best_risk:
            best_risk = ev_risk
            lbl = "High" if ev_risk == 3 else "Moderate"
            best_msg = f"{lbl} Cedar-Apple Rust infection risk ({hours}h wet @ {avg_t:.0f}°F, rain={rain:.2f}\")"

    return best_risk, best_msg


# --- 3. Dogwood Anthracnose ---


def dogwood_anthracnose_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """Discula destructiva: cool (50-70°F) + prolonged wetness during spring/early summer."""
    month, _ = _month_day(target_date)
    if month < 4 or month > 9:
        return 1, "Off-season (host foliage dormant)"

    rows = _fetch_hourly(station_id, target_date, limit=72)
    if len(rows) < 24:
        return 0, "Insufficient weather data"

    temps = [r["temp"] for r in rows if r["temp"] is not None]
    if not temps:
        return 0, "Insufficient weather data"

    avg_temp = sum(temps) / len(temps)
    max_temp = max(temps)
    wet_hours = sum(
        1
        for r in rows
        if (r["leaf_wetness"] or 0.0) > 0.5
        or (r["rainfall"] or 0.0) > 0.0
        or (r["rh"] is not None and r["rh"] >= 90.0)
    )

    if max_temp > 85.0:
        return 1, f"Suppressed by heat (Max {max_temp:.0f}°F > 85°F)"

    if 52.0 <= avg_temp <= 68.0 and wet_hours >= 24:
        return 3, f"High Dogwood Anthracnose risk ({wet_hours}h wet/72h, avg {avg_temp:.0f}°F)"
    if 48.0 <= avg_temp <= 72.0 and wet_hours >= 12:
        return 2, f"Moderate Dogwood Anthracnose pressure ({wet_hours}h wet/72h, avg {avg_temp:.0f}°F)"
    return 1, f"Low Dogwood Anthracnose risk ({wet_hours}h wet/72h)"


# --- 4. Brown Rot (Stone Fruit / Flowering Cherry) ---


def brown_rot_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """Monilinia fructicola: critical during bloom (Apr-May) and fruit ripening (Jul-Sep)."""
    month, _ = _month_day(target_date)
    if month < 4 or month > 9:
        return 1, "Off-season (dormant)"

    rows = _fetch_hourly(station_id, target_date, limit=24)
    if not rows:
        return 0, "Insufficient weather data"

    wet_rows = [
        r
        for r in rows
        if (r["leaf_wetness"] or 0.0) > 0.5
        or (r["rainfall"] or 0.0) > 0.0
        or (r["rh"] is not None and r["rh"] >= 90.0)
    ]
    wet_hours = len(wet_rows)
    if wet_hours < 5:
        return 1, f"Too dry for Brown Rot ({wet_hours}h wet/24h)"

    wet_temps = [r["temp"] for r in wet_rows if r["temp"] is not None]
    avg_wet_t = sum(wet_temps) / len(wet_temps) if wet_temps else 0.0

    if 68.0 <= avg_wet_t <= 77.0:
        if wet_hours >= 12:
            return 3, f"High Brown Rot risk ({wet_hours}h wet @ {avg_wet_t:.0f}°F)"
        return 2, f"Moderate Brown Rot risk ({wet_hours}h wet @ {avg_wet_t:.0f}°F)"
    if (58.0 <= avg_wet_t < 68.0) or (77.0 < avg_wet_t <= 85.0):
        if wet_hours >= 10:
            return 2, f"Moderate Brown Rot risk ({wet_hours}h wet @ {avg_wet_t:.0f}°F)"
    return 1, f"Low Brown Rot risk ({wet_hours}h wet @ {avg_wet_t:.0f}°F)"


# --- 5. Boxwood Blight: Coop / USPest / CT CAES Degree-Hours during Leaf Wetness ---


def boxwood_blight_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """
    Calonectria pseudonaviculata infection risk model (Coop / USPest / CT CAES):
      - Accumulates wet Degree-Hours (base 46°F, upper cutoff 85°F; optimal 70-77°F)
        during continuous leaf wetness (minimum >= 5 continuous wet hours).
      - Resets accumulation after >= 4 consecutive dry hours.
    """
    rows = _fetch_hourly(station_id, target_date, limit=72)
    if len(rows) < 24:
        return 0, "Insufficient weather data"

    ordered = sorted(rows, key=lambda r: r["timestamp"])

    max_dh = 0.0
    max_wet_hrs = 0
    cur_dh = 0.0
    cur_wet_hrs = 0
    dry_streak = 0

    for r in ordered:
        t = r["temp"]
        is_wet = (
            (r["leaf_wetness"] or 0.0) > 0.5
            or (r["rainfall"] or 0.0) > 0.0
            or (r["rh"] is not None and r["rh"] >= 90.0)
        )
        if is_wet and t is not None:
            dry_streak = 0
            if 46.0 <= t <= 85.0:
                cur_wet_hrs += 1
                # Peak growth 70-77°F; taper above 78°F toward 85°F cutoff
                eff_dh = (t - 46.0) if t <= 77.0 else max(0.0, (77.0 - 46.0) * (85.0 - t) / 8.0)
                cur_dh += eff_dh
                if cur_wet_hrs >= 5 and cur_dh > max_dh:
                    max_dh = cur_dh
                    max_wet_hrs = cur_wet_hrs
        else:
            dry_streak += 1
            if dry_streak >= 4:
                cur_dh = 0.0
                cur_wet_hrs = 0

    # Thresholds: ~120 DH (~5h @ 70°F) = initial infection; >=300 DH (~12h @ 71°F) = severe
    if max_wet_hrs >= 10 and max_dh >= 260.0:
        return (
            3,
            f"High Boxwood Blight infection risk ({max_wet_hrs}h continuous wet, {max_dh:.0f} wet DH; protect susceptible Buxus)",
        )
    if max_wet_hrs >= 5 and max_dh >= 110.0:
        return (
            2,
            f"Moderate Boxwood Blight risk ({max_wet_hrs}h continuous wet, {max_dh:.0f} wet DH)",
        )
    return 1, f"Low Boxwood Blight risk (max continuous wet={max_wet_hrs}h)"


# --- 6. Beech Leaf Disease (BLD) Nematode (Litylenchus crenatae ssp. mccannii) ---


def beech_leaf_disease_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """
    Hybrid Host Phenology + Surface-Moisture Migration & CT Treatment Timing Model
    for Beech Leaf Disease nematode (CT CAES / Bartlett Tree Research Labs):
      - Apr 20 – May 25 (~100+ GDD32 post-budbreak): Symptom scouting (damage locked in).
      - May 1 – Aug 31: PolyPhosphite 30 soil drench window (2x ~30d apart, trees <5" DBH).
      - Jun 1 – Sep 10: Arbotect 20-S root-flare macro-injection window (biennial, mature trees).
      - Jul 20 – Oct 31: Active nematode bud-migration & rain-splash spread risk
        (driven by rain > 0.05" or >= 8h leaf wetness; Fluopyram foliar window late Jul–early Sep).
    """
    month, day = _month_day(target_date)
    rows = _fetch_hourly(station_id, target_date, limit=72)
    gdd32 = get_cumulative_gdd(32, station_id, target_date=target_date)

    rain_72h = sum((r["rainfall"] or 0.0) for r in rows)
    wet_hrs_72h = sum(
        1
        for r in rows
        if (r["leaf_wetness"] or 0.0) > 0.5
        or (r["rainfall"] or 0.0) > 0.0
        or (r["rh"] is not None and r["rh"] >= 90.0)
    )

    # Late July – October: Peak Bud Migration & Rain-Splash Spread + Foliar Nematicide Window
    if (month == 7 and day >= 20) or month in (8, 9, 10):
        in_fluopyram = (month == 7 and day >= 20) or month == 8 or (month == 9 and day <= 10)
        tx_note = (
            " | Fluopyram foliar + Arbotect macro-injection window open"
            if in_fluopyram
            else " | Peak bud colonization underway"
        )
        if rain_72h >= 0.15 or wet_hrs_72h >= 18:
            return (
                3,
                f"High BLD Nematode Migration & Spread Risk (rain={rain_72h:.2f}\", {wet_hrs_72h}h wet/72h){tx_note}",
            )
        return (
            2,
            f"Active BLD Bud-Migration Season (drier foliage currently; rain={rain_72h:.2f}\"){tx_note}",
        )

    # June – Mid July: Systemic Macro-Injection (Arbotect 20-S) + Phosphite Soil Drench Window
    if month == 6 or (month == 7 and day < 20):
        return (
            2,
            "BLD Treatment Window Open — intra-foliar nematode multiplication; optimal timing for Arbotect 20-S macro-injection (mature trees) & PolyPhosphite 30 soil drench (<5\" DBH)",
        )

    # Late April – May: Bud Break / Symptom Expression & Early Phosphite Window
    if (month == 4 and day >= 20) or month == 5:
        return (
            2,
            f"BLD Symptom Expression & Scouting (bud break; GDD32={gdd32:.0f}) — interveinal banding locked in; PolyPhosphite 30 soil drench window opens in May",
        )

    return 1, "BLD Overwintering inside dormant beech buds (nematodes inactive externally)"


# --- 7. Beech Bark Disease (BBD) Complex: Beech Scale + Neonectria ---


def beech_bark_disease_risk(
    station_id: Optional[str] = None, target_date: Optional[str] = None
) -> Tuple[int, str]:
    """
    Two-part Beech Bark Disease model:
      - Part A: Beech Scale (Cryptococcus fagisuga) crawler emergence window
        (CT Guide early hatch Jun 15–Jul 15 [620-1100 GDD50]; peak Northeast crawlers
        Aug–Oct; heavy rain washes off exposed crawlers).
      - Part B: Neonectria spp. cool-wet ascospore dispersal (>40°F + rain/wet bark
        in fall/spring) + drought-stress canker progression note.
    """
    month, day = _month_day(target_date)
    rows = _fetch_hourly(station_id, target_date, limit=72)
    gdd50 = get_cumulative_gdd(50, station_id, target_date=target_date)

    rain_72h = sum((r["rainfall"] or 0.0) for r in rows)
    wet_hrs_72h = sum(
        1
        for r in rows
        if (r["leaf_wetness"] or 0.0) > 0.5 or (r["rainfall"] or 0.0) > 0.0
    )
    temps = [r["temp"] for r in rows if r["temp"] is not None]
    avg_temp = sum(temps) / len(temps) if temps else 50.0

    # Peak Beech Scale Crawler Window (Aug – Oct) + Fall Neonectria Spore Dispersal
    if month in (8, 9, 10):
        washoff = " (heavy rain temporarily washes off exposed crawlers)" if rain_72h >= 1.5 else ""
        neonectria = (
            " + Active Neonectria wet-bark spore dispersal"
            if (month in (9, 10) and rain_72h >= 0.2 and avg_temp >= 40.0)
            else ""
        )
        return (
            3,
            f"High BBD Activity — Peak Beech Scale crawler emergence & bark colonization{washoff}{neonectria} (soap/oil/bark-wash window)",
        )

    # Early CT Crawler Hatch (Jun 15 – Jul 31 / 620-1100 GDD50)
    if (month == 6 and day >= 15) or month == 7 or (620.0 <= gdd50 <= 1100.0):
        return (
            2,
            f"Beech Scale egg-laying & early crawler hatch (GDD50={gdd50:.0f}); monitor white woolly wax on trunks & relieve drought stress",
        )

    # Cool-Wet Spring / Late-Fall Neonectria Ascospore Dispersal
    if month in (3, 4, 5, 11) and avg_temp >= 40.0 and (rain_72h >= 0.25 or wet_hrs_72h >= 18):
        dormant_note = " | Dormant oil window for scale" if month in (3, 4) else ""
        return (
            2,
            f"Moderate BBD — Cool, wet Neonectria ascospore dispersal conditions (rain={rain_72h:.2f}\", {avg_temp:.0f}°F){dormant_note}",
        )

    if month in (3, 4):
        return 1, "Beech Scale dormant oil window (late winter/early spring, >40°F)"

    return 1, "Low BBD surface activity (scale nymphs overwintering under wax)"
