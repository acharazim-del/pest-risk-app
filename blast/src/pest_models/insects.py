from datetime import datetime, timedelta
from typing import Optional, Tuple

from ..database import get_db
from ..gdd import get_cumulative_gdd


def _effective_date(target_date: Optional[str]) -> str:
    if target_date:
        return target_date[:10]
    return datetime.now().strftime("%Y-%m-%d")


def _recent_daily_rows(
    station_id: Optional[str], end_date: str, days: int
) -> list:
    end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()
    start_str = (end_dt - timedelta(days=days - 1)).isoformat()
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT date, tmax, tmin, rainfall_total, et0_total,
                   soil_moisture_surface, soil_moisture_root
            FROM daily_summary
            WHERE date >= ? AND date <= ?
              AND (station_id = ? OR ? IS NULL)
            ORDER BY date ASC
            """,
            (start_str, end_date, station_id, station_id),
        )
        return cur.fetchall()
    finally:
        conn.close()


def _winter_min_temp(station_id: Optional[str], year: int) -> Optional[float]:
    """Returns lowest Tmin recorded between Dec 1 of (year-1) and Mar 15 of `year`."""
    start_str = f"{year - 1}-12-01"
    end_str = f"{year}-03-15"
    conn = get_db()
    try:
        cur = conn.cursor()
        # Check historical_daily_climate first (has prior December), then daily_summary
        cur.execute(
            """
            SELECT MIN(tmin) AS min_t
            FROM (
                SELECT tmin FROM historical_daily_climate
                WHERE date >= ? AND date <= ? AND (station_id = ? OR ? IS NULL)
                UNION ALL
                SELECT tmin FROM daily_summary
                WHERE date >= ? AND date <= ? AND (station_id = ? OR ? IS NULL)
            )
            """,
            (start_str, end_str, station_id, station_id, start_str, end_str, station_id, station_id),
        )
        row = cur.fetchone()
        return float(row["min_t"]) if row and row["min_t"] is not None else None
    finally:
        conn.close()


def _recent_5d_mean_temp(station_id: Optional[str], end_date: str) -> Optional[float]:
    rows = _recent_daily_rows(station_id, end_date, days=5)
    vals = [
        (r["tmax"] + r["tmin"]) / 2.0
        for r in rows
        if r["tmax"] is not None and r["tmin"] is not None
    ]
    return sum(vals) / len(vals) if vals else None


# --- Generic Registry-Driven GDD Calculator (Fixes uncapped & multi-gen scale keys!) ---


def generic_pest_risk(
    pest_config: dict,
    station_id: Optional[str] = None,
    target_date: Optional[str] = None,
) -> Tuple[int, str]:
    """
    Evaluates any GDD-based pest in `pest_registry.json` respecting BOTH `min` and `max`
    bounds and handling multi-generation keys (`high_gen1`, `high_gen2`, `high_crawlers`,
    `moderate_*`, `dormant_*`).
    """
    base_temp = int(pest_config.get("data_requirements", {}).get("gdd_base", 50))
    gdd = get_cumulative_gdd(base_temp, station_id, target_date=target_date)
    thresholds = pest_config.get("thresholds", {})
    pest_name = pest_config.get("name", "Pest")

    best_risk = 1
    best_label = None

    for key, rng in thresholds.items():
        lo = float(rng.get("min", 0))
        hi = float(rng.get("max", 99999))
        if lo <= gdd <= hi:
            k_low = key.lower()
            if "high" in k_low:
                lvl = 3
            elif "moderate" in k_low or "scout" in k_low or "onset" in k_low:
                lvl = 2
            else:
                lvl = 1
            if lvl >= best_risk:
                best_risk = lvl
                best_label = rng.get("label") or key.replace("_", " ")

    if best_risk == 3:
        return 3, f"{pest_name} — {best_label or 'peak vulnerable window'} (GDD{base_temp}={gdd:.0f})"
    if best_risk == 2:
        return 2, f"{pest_name} — {best_label or 'moderate/scouting window'} (GDD{base_temp}={gdd:.0f})"
    if best_label and "dormant" in best_label.lower():
        return 1, f"{pest_name} — {best_label} (GDD{base_temp}={gdd:.0f})"
    return 1, f"Low {pest_name} activity (GDD{base_temp}={gdd:.0f})"


# --- 1. Winter Moth ---


def winter_moth_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """Operophtera brumata: single-generation early spring defoliator."""
    gdd = get_cumulative_gdd(50, station_id, target_date=target_date)
    if 50 <= gdd <= 400:
        return 3, f"Winter Moth peak larval feeding in buds/leaves (GDD50={gdd:.0f}; Btk/spinosad window)"
    if 20 <= gdd < 50:
        return 2, f"Winter Moth egg hatch beginning / delayed-dormant window (GDD50={gdd:.0f})"
    if 400 < gdd <= 600:
        return 2, f"Winter Moth late larvae approaching soil pupation (GDD50={gdd:.0f})"
    if gdd > 600:
        return 1, f"Winter Moth pupating/dormant (GDD50={gdd:.0f})"
    return 1, f"Winter Moth overwintering eggs — dormant oil window (GDD50={gdd:.0f})"


# --- 2. Bagworm (NEW: GDD50 + Winter Cold Mortality Filter) ---


def bagworm_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """
    Thyridopteryx ephemeraeformis:
      - 400-599 GDD50: Early hatch watch (CT Insect Guide onset).
      - 600-900 GDD50: Peak egg hatch & young-larva vulnerable window (Btk/spinosad).
      - 901-1150 GDD50: Late-instar cutoff (Btk efficacy drops sharply).
      - >1150 GDD50: Pupation / non-feeding (hand-pick bags).
      - Winter LT50 modifier: winter Tmin <= 0°F suppresses overwintering egg clusters.
    """
    end_date = _effective_date(target_date)
    year = int(end_date[:4])
    gdd = get_cumulative_gdd(50, station_id, target_date=end_date)
    w_min = _winter_min_temp(station_id, year)

    cold_note = ""
    if w_min is not None:
        if w_min <= 0.0:
            cold_note = f" [Winter cold suppression: Tmin={w_min:.0f}°F ≤ 0°F]"
        elif w_min >= 7.0:
            cold_note = f" [Mild winter favored egg survival: Tmin={w_min:.0f}°F]"

    if 600 <= gdd <= 900:
        lvl = 2 if (w_min is not None and w_min <= -2.0) else 3
        return (
            lvl,
            f"Bagworm peak hatch & vulnerable young larvae — optimal Btk/spinosad window (GDD50={gdd:.0f}){cold_note}",
        )
    if 400 <= gdd < 600:
        return (
            2,
            f"Bagworm early egg-hatch watch on conifers (GDD50={gdd:.0f}; prepare Btk){cold_note}",
        )
    if 900 < gdd <= 1150:
        return (
            2,
            f"Bagworm late-instar cutoff — Btk efficacy declining (GDD50={gdd:.0f}){cold_note}",
        )
    if gdd > 1150:
        return 1, f"Bagworm pupating/non-feeding — chemical sprays ineffective; hand-pick bags (GDD50={gdd:.0f})"
    return 1, f"Bagworm overwintering eggs in bags — hand-remove old bags (GDD50={gdd:.0f}){cold_note}"


# --- 3. Spongy Moth / Gypsy Moth (NEW: GDD50 + Entomophaga maimaiga Biocontrol Modifier) ---


def spongy_moth_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """
    Lymantria dispar:
      - 80-100 GDD50: Egg hatch initiation.
      - 100-448 GDD50: Early-instar vulnerable spray window (1st-3rd instars; optimal Btk).
      - 450-900 GDD50: Peak defoliation (late instars; Btk ineffective).
      - >900 GDD50: Pupation cutoff.
      - Biocontrol modifier: May-June rain > 7.9" triggers Entomophaga maimaiga fungal epizootic.
    """
    end_date = _effective_date(target_date)
    year = int(end_date[:4])
    gdd = get_cumulative_gdd(50, station_id, target_date=end_date)

    # Check May 1 -> min(Jun 30, end_date) rainfall for Entomophaga maimaiga epizootic
    may1 = f"{year}-05-01"
    jun30 = min(f"{year}-06-30", end_date)
    spring_rain = 0.0
    wet_days = 0
    if end_date >= may1:
        conn = get_db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT rainfall_total FROM daily_summary
                WHERE date >= ? AND date <= ? AND (station_id = ? OR ? IS NULL)
                """,
                (may1, jun30, station_id, station_id),
            )
            for r in cur.fetchall():
                rf = r["rainfall_total"] or 0.0
                spring_rain += rf
                if rf >= 0.1:
                    wet_days += 1
        finally:
            conn.close()

    fungus_note = ""
    fungal_suppression = False
    if end_date >= f"{year}-05-20":
        if spring_rain >= 7.9 and wet_days >= 12:
            fungal_suppression = True
            fungus_note = f" [E. maimaiga fungal suppression HIGH: {spring_rain:.1f}\" May-Jun rain]"
        elif end_date >= f"{year}-06-10" and spring_rain < 4.0:
            fungus_note = f" [Dry spring ({spring_rain:.1f}\") suppresses E. maimaiga — outbreak escape risk]"

    if 100 <= gdd <= 448:
        lvl = 2 if fungal_suppression else 3
        return (
            lvl,
            f"Spongy Moth early-instar vulnerable window (1st–3rd instar; optimal Btk/spinosad; GDD50={gdd:.0f}){fungus_note}",
        )
    if 448 < gdd <= 900:
        lvl = 2 if fungal_suppression else 3
        return (
            lvl,
            f"Spongy Moth peak defoliation (late instars — Btk ineffective; GDD50={gdd:.0f}){fungus_note}",
        )
    if 80 <= gdd < 100:
        return 2, f"Spongy Moth egg hatch beginning (GDD50={gdd:.0f})"
    if gdd > 900:
        return 1, f"Spongy Moth pupating / adult flight — feeding ended (GDD50={gdd:.0f}){fungus_note}"
    return 1, f"Spongy Moth overwintering egg masses — scout/scrape or dormant oil (GDD50={gdd:.0f})"


# --- 4. Cottony Maple Leaf Scale (Pulvinaria acericola) ---


def cottony_maple_leaf_scale_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """
    Pulvinaria acericola: overwintered females migrate to LEAF UNDERSIDES to form
    white cottony ovisacs; crawlers hatch 620-1265 GDD50 (peak 802-1265, tail ~1300).
    """
    gdd = get_cumulative_gdd(50, station_id, target_date=target_date)
    if 802 <= gdd <= 1265:
        return (
            3,
            f"Cottony Maple Leaf Scale peak crawler hatch on leaf undersides (GDD50={gdd:.0f}; oil/soap/IGR window; conserve lady beetles)",
        )
    if 620 <= gdd < 802 or 1265 < gdd <= 1350:
        return (
            2,
            f"Cottony Maple Leaf Scale early/late crawler activity — check leaf undersides (GDD50={gdd:.0f})",
        )
    if 450 <= gdd < 620:
        return 2, f"Cottony Maple Leaf Scale ovisacs forming on leaf undersides — set tape traps (GDD50={gdd:.0f})"
    if 10 <= gdd <= 64:
        return 1, f"Dormant oil window (GDD50={gdd:.0f}; caution on sugar/Japanese maple oil phytotoxicity)"
    return 1, f"Cottony Maple Leaf Scale settled/dormant (GDD50={gdd:.0f})"


# --- 5. Hemlock Woolly Adelgid (Fixed Biology + Winter Cold Mortality) ---


def hemlock_woolly_adelgid_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """
    Adelges tsugae: active cool-season feeding Oct-May, spring crawlers 200-500 GDD50,
    SUMMER AESTIVATION (dormant Jun-Sep), plus lethal winter cold check (Tmin <= -5°F).
    """
    end_date = _effective_date(target_date)
    year = int(end_date[:4])
    month = int(end_date[5:7])
    gdd = get_cumulative_gdd(50, station_id, target_date=end_date)
    w_min = _winter_min_temp(station_id, year)

    cold_note = ""
    if w_min is not None and w_min <= -5.0:
        cold_note = f" [Severe winter cold mortality likely: Tmin={w_min:.0f}°F]"

    # Spring crawler window (progrediens + sistens eggs/crawlers)
    if 200 <= gdd <= 500 and month <= 6:
        return (
            3,
            f"HWA active spring crawlers — prime horticultural oil / systemic window (GDD50={gdd:.0f}){cold_note}",
        )
    # Late winter / early spring active feeding & ovisacs
    if (month in (3, 4, 5) and gdd < 200):
        return (
            2,
            f"HWA white woolly ovisacs & active feeding — spring oil/dinotefuran/imidacloprid window (GDD50={gdd:.0f}){cold_note}",
        )
    # Summer aestivation (dormant nymphs — LOW feeding risk)
    if month in (6, 7, 8, 9) and gdd > 500:
        return 1, f"HWA in summer aestivation (dormant on twigs; GDD50={gdd:.0f})"
    # Fall reactivation (Oct-Nov) — nymphs break aestivation and resume feeding!
    if month in (10, 11):
        return (
            2,
            "HWA breaking summer aestivation — fall feeding & prime fall horticultural oil/systemic treatment window",
        )
    return 1, f"HWA cool-season sistens feeding / overwintering{cold_note}"


# --- 6. Spruce Spider Mite (Cool-Season Bi-Modal: Spring + Fall Reactivation) ---


def spruce_spider_mite_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """
    Oligonychus ununguis: cool-season mite active in Spring (7-121 & 192-363 GDD50),
    dormant during summer heat (>85°F), and reactivating in Fall when 5d mean drops to 45-72°F.
    """
    end_date = _effective_date(target_date)
    month = int(end_date[5:7])
    gdd = get_cumulative_gdd(50, station_id, target_date=end_date)
    mean_5d = _recent_5d_mean_temp(station_id, end_date)

    if month in (3, 4, 5, 6):
        if 7 <= gdd <= 121 or 192 <= gdd <= 363:
            return 3, f"Spruce Spider Mite active spring generation (GDD50={gdd:.0f}; beat-sheet scout conifers)"
        if 121 < gdd < 192 or 363 < gdd <= 450:
            return 2, f"Spruce Spider Mite spring transition window (GDD50={gdd:.0f})"

    if month in (7, 8) and (mean_5d is None or mean_5d >= 75.0):
        return 1, f"Spruce Spider Mite summer heat aestivation (5d avg {mean_5d:.0f}°F)" if mean_5d else "Summer aestivation"

    if month in (9, 10, 11) and mean_5d is not None and 45.0 <= mean_5d <= 72.0:
        return 3, f"Spruce Spider Mite FALL reactivation active (5d avg {mean_5d:.0f}°F; cool-season feeding resumes)"

    return 1, f"Low Spruce Spider Mite activity (GDD50={gdd:.0f})"


# --- 7. Turf Insects (Upgraded with Moisture, Cutoffs, and Life-Stage Splits) ---


def cutworm_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """Black Cutworm — overlapping summer generations with late-fall cold cutoff."""
    end_date = _effective_date(target_date)
    gdd = get_cumulative_gdd(50, station_id, target_date=end_date)
    mean_5d = _recent_5d_mean_temp(station_id, end_date)

    if mean_5d is not None and mean_5d < 50.0 and gdd >= 300:
        return 1, f"Cutworm suppressed by cool late-season temps (5d avg {mean_5d:.0f}°F)"
    if gdd >= 300:
        return 3, f"Cutworm larval feeding window (overlapping generations; GDD50={gdd:.0f})"
    if 200 <= gdd < 300:
        return 2, f"Approaching Cutworm activity (GDD50={gdd:.0f})"
    return 1, f"Outside Cutworm window (GDD50={gdd:.0f})"


def armyworm_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """Armyworm — larval window with late-season cold cutoff."""
    end_date = _effective_date(target_date)
    gdd = get_cumulative_gdd(50, station_id, target_date=end_date)
    mean_5d = _recent_5d_mean_temp(station_id, end_date)

    if mean_5d is not None and mean_5d < 50.0 and gdd >= 250:
        return 1, f"Armyworm suppressed by cold temps (5d avg {mean_5d:.0f}°F)"
    if 250 <= gdd <= 900:
        return 3, f"Armyworm peak larval activity (GDD50={gdd:.0f})"
    if 150 <= gdd < 250 or 900 < gdd <= 1200:
        return 2, f"Armyworm activity possible (GDD50={gdd:.0f})"
    return 1, f"Low Armyworm pressure (GDD50={gdd:.0f})"


def ataenius_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """Black Turfgrass Ataenius — bi-modal 1st & 2nd generation peaks."""
    gdd = get_cumulative_gdd(50, station_id, target_date=target_date)
    if 200 <= gdd <= 550:
        return 3, f"Ataenius 1st-gen adult flight & egg-laying peak (GDD50={gdd:.0f})"
    if 1200 <= gdd <= 1800:
        return 3, f"Ataenius 2nd-gen adult flight & larval window (GDD50={gdd:.0f})"
    if 550 < gdd < 1200:
        return 2, f"Ataenius between generations / 1st-gen larvae developing (GDD50={gdd:.0f})"
    if gdd > 1800:
        return 1, f"Ataenius overwintering period (GDD50={gdd:.0f})"
    return 1, f"Outside Ataenius activity window (GDD50={gdd:.0f})"


def white_grub_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """
    White Grub Complex (Japanese Beetle / Oriental Beetle / European Chafer):
      - 700-899 GDD50: Approaching adult flight.
      - 900-1400 GDD50: Preventive window (adult flight & egg-laying).
      - 1400-1900 GDD50: Peak Curative window (1st-2nd instar hatch, most vulnerable).
      - 1900-2250 GDD50: Late-season 3rd instar feeding.
      - Soil moisture modifier: dry surface soil (<0.15 m³/m³) reduces egg survival / drives grubs deep.
    """
    end_date = _effective_date(target_date)
    gdd = get_cumulative_gdd(50, station_id, target_date=end_date)
    rows = _recent_daily_rows(station_id, end_date, days=10)
    sm_vals = [r["soil_moisture_surface"] for r in rows if r["soil_moisture_surface"] is not None]
    avg_sm = sum(sm_vals) / len(sm_vals) if sm_vals else None
    dry_note = (
        f" [Dry surface soil SM={avg_sm:.2f}: egg desiccation / deeper grubs]"
        if (avg_sm is not None and avg_sm < 0.15)
        else ""
    )

    if 1400 <= gdd <= 1900:
        lvl = 2 if (avg_sm is not None and avg_sm < 0.13) else 3
        return (
            lvl,
            f"White Grub peak 1st–2nd instar hatch — prime curative window (GDD50={gdd:.0f}){dry_note}",
        )
    if 900 <= gdd < 1400:
        return (
            3,
            f"White Grub adult flight & egg-laying — prime preventive window (GDD50={gdd:.0f}){dry_note}",
        )
    if 700 <= gdd < 900:
        return 2, f"Approaching White Grub adult emergence (GDD50={gdd:.0f})"
    if 1900 < gdd <= 2250:
        return 2, f"White Grub late-season 3rd-instar feeding (GDD50={gdd:.0f})"
    if gdd > 2250:
        return 1, f"White Grubs moving deeper to overwinter (GDD50={gdd:.0f})"
    return 1, f"Low White Grub pressure (GDD50={gdd:.0f})"


def chinch_bug_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """
    Hairy Chinch Bug — HYBRID GDD50 phenology gate × 14-day hot/dry weather amplifier.
    Cool/wet stretches promote Beauveria fungal suppression even at high GDD.
    """
    end_date = _effective_date(target_date)
    gdd = get_cumulative_gdd(50, station_id, target_date=end_date)
    mean_5d = _recent_5d_mean_temp(station_id, end_date)

    if mean_5d is not None and mean_5d < 55.0:
        return 1, f"Chinch Bugs dormant — cool temps (5d avg {mean_5d:.0f}°F)"
    if gdd < 200:
        return 1, f"Outside Chinch Bug GDD window (GDD50={gdd:.0f})"

    rows = _recent_daily_rows(station_id, end_date, days=14)
    hot_days = sum(1 for r in rows if r["tmax"] is not None and r["tmax"] >= 80.0)
    rain_14d = sum((r["rainfall_total"] or 0.0) for r in rows)
    et0_14d = sum((r["et0_total"] or 0.0) for r in rows)
    wb_14d = rain_14d - et0_14d

    if gdd >= 500:
        if hot_days >= 5 and (wb_14d < -0.5 or rain_14d < 1.0):
            return (
                3,
                f"High Chinch Bug risk — hot/dry turf stress ({hot_days}d ≥80°F, 14d P-ET₀={wb_14d:+.1f}\", GDD50={gdd:.0f})",
            )
        if rain_14d >= 3.0:
            return (
                1,
                f"Chinch Bug suppressed by wet weather / Beauveria fungus (14d rain={rain_14d:.1f}\", GDD50={gdd:.0f})",
            )
        return (
            2,
            f"Moderate Chinch Bug risk — active GDD window, mild moisture (14d rain={rain_14d:.1f}\", GDD50={gdd:.0f})",
        )

    return 2, f"Early Chinch Bug nymph activity beginning (GDD50={gdd:.0f})"


# --- 8. Vectors: Ticks & Mosquitoes (Combined Thermal + Phenology/Moisture Models) ---


def tick_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """
    Black-legged & Dog Ticks — Combined Questing Temp Gate + Seasonal Life-Stage Peak
    + Hot/Dry Desiccation Damper:
      - Questing gate: daily Tmax >= 40°F (captures mild winter/fall adult questing).
      - Peak Lyme nymph window: GDD32 400–1400 (May–July) -> High Risk.
      - Fall adult questing peak: Oct–Nov with Tmax 40–68°F -> High Risk.
      - Mid-summer desiccation damper: Tmax > 85°F + low afternoon RH suppresses questing.
    """
    end_date = _effective_date(target_date)
    month = int(end_date[5:7])
    gdd32 = get_cumulative_gdd(32, station_id, target_date=end_date)

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT MAX(temp) AS max_t, MIN(rh) AS min_rh
            FROM weather_hourly
            WHERE date(timestamp) = ? AND (station_id = ? OR ? IS NULL)
            """,
            (end_date, station_id, station_id),
        )
        row = cur.fetchone()
    finally:
        conn.close()

    max_temp = row["max_t"] if row and row["max_t"] is not None else None
    min_rh = row["min_rh"] if row and row["min_rh"] is not None else None

    if max_temp is None:
        drows = _recent_daily_rows(station_id, end_date, days=1)
        max_temp = drows[-1]["tmax"] if drows and drows[-1]["tmax"] is not None else 0.0

    if max_temp < 40.0:
        return 1, f"Too cold for tick questing (Max {max_temp:.0f}°F < 40°F)"

    hot_dry = max_temp >= 86.0 and (min_rh is not None and min_rh < 45.0)
    if 900 <= gdd32 <= 3200 and month in (5, 6, 7):
        if hot_dry:
            return 2, f"Tick nymph season — questing damped by hot/dry air (Max {max_temp:.0f}°F, min RH {min_rh:.0f}%)"
        return 3, f"High Tick Risk — peak Lyme nymph questing window (GDD32={gdd32:.0f}, Max {max_temp:.0f}°F)"

    if month in (10, 11) and 42.0 <= max_temp <= 68.0:
        return 3, f"High Tick Risk — fall adult black-legged tick peak (Max {max_temp:.0f}°F)"

    if hot_dry:
        return 1, f"Tick questing suppressed by heat/low humidity (Max {max_temp:.0f}°F, min RH {min_rh:.0f}%)"

    return 2, f"Moderate Tick activity — above 40°F questing threshold (Max {max_temp:.0f}°F, GDD32={gdd32:.0f})"


def mosquito_risk(station_id=None, target_date=None) -> Tuple[int, str]:
    """
    Mosquitoes (Culex / Aedes) — Temperature Activity Curve + Lagged 7–14 Day
    Standing-Water Rainfall Signal (larval cohort development takes ~7–10 days post-rain).
    """
    end_date = _effective_date(target_date)
    rows_14d = _recent_daily_rows(station_id, end_date, days=14)
    if not rows_14d:
        return 0, "Insufficient weather data"

    today_row = rows_14d[-1]
    max_temp = today_row["tmax"] if today_row["tmax"] is not None else 0.0

    # Lagged standing-water rainfall: days -14 to -5 (larval emergence window)
    lag_rows = rows_14d[:-4] if len(rows_14d) > 4 else rows_14d
    lag_rain = sum((r["rainfall_total"] or 0.0) for r in lag_rows)
    total_14d_rain = sum((r["rainfall_total"] or 0.0) for r in rows_14d)

    if max_temp < 50.0:
        return 1, f"Too cold for mosquitoes (Max {max_temp:.0f}°F < 50°F)"
    if max_temp >= 95.0:
        return 2, f"Mosquito flight damped by extreme heat (Max {max_temp:.0f}°F; lagged rain={lag_rain:.2f}\")"

    if max_temp >= 70.0 and (lag_rain >= 1.0 or total_14d_rain >= 1.5):
        return (
            3,
            f"High Mosquito pressure — warm ({max_temp:.0f}°F) + standing-water emergence cohort (lagged rain={lag_rain:.2f}\")",
        )
    if max_temp >= 65.0 and total_14d_rain >= 0.4:
        return (
            2,
            f"Moderate Mosquito activity (Max {max_temp:.0f}°F, 14d rain={total_14d_rain:.2f}\")",
        )
    if max_temp >= 70.0:
        return 2, f"Moderate Mosquito activity — warm ({max_temp:.0f}°F) but dry breeding habitat (14d rain={total_14d_rain:.2f}\")"
    return 1, f"Low Mosquito activity (Max {max_temp:.0f}°F, 14d rain={total_14d_rain:.2f}\")"
