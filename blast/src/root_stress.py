"""
Stateful Multi-Year Compounding Root-Stress & Fine-Root Reserve Model.

Models Manion's Decline Disease Spiral for landscape trees:
  - Evaluates 5 full years of monthly water balance (P - ET0) and root-zone soil moisture
    normalized by site USDA Available Water Storage (AWS) and drainage class.
  - Detects BOTH major drought events (fine-root cavitation/desiccation) AND major
    saturation events (root hypoxia / Phytophthora / Armillaria feeder-root loss).
  - Compounds consecutive stressors: losing fine roots in Year N-1 lowers `root_reserve`,
    making Year N's drought or saturation event disproportionately more damaging, plus
    explicit Wet->Dry (shallow-root desiccation) and Dry->Wet (root-rot) whiplash penalties.
  - Persists chronic root-reserve debt even when the latest 60 days have benign weather.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from .data_models import SoilData


def _drainage_saturation_factor(drainage_class: str, restrictive_depth_cm: Optional[float]) -> float:
    """Returns multiplier >1 for poorly drained / shallow-restrictive soils, <1 for excessively drained."""
    dc = (drainage_class or "").lower()
    factor = 1.0
    if "very poorly" in dc:
        factor = 1.65
    elif "poorly" in dc:
        factor = 1.45
    elif "somewhat poorly" in dc:
        factor = 1.25
    elif "moderately well" in dc:
        factor = 1.05
    elif "somewhat excessively" in dc:
        factor = 0.70
    elif "excessively" in dc:
        factor = 0.55

    if restrictive_depth_cm is not None and 0 < restrictive_depth_cm < 65:
        factor *= 1.15
    return factor


def _aws_drought_factor(aws_cm: float, sand_pct: float) -> float:
    """Returns multiplier >1 for low-AWS / sandy glacial outwash soils, <1 for deep loams."""
    if aws_cm <= 0:
        return 1.0
    # Typical CT silt loam AWS(0-100cm) ~ 13-16 cm; sandy Hinckley/Windsor ~ 4-8 cm
    if aws_cm < 6.0:
        factor = 1.45
    elif aws_cm < 10.0:
        factor = 1.25
    elif aws_cm < 14.0:
        factor = 1.05
    else:
        factor = 0.90
    if sand_pct > 75:
        factor *= 1.10
    return factor


def evaluate_compounding_root_stress(
    daily_climate: List[dict],
    soil: Optional[SoilData],
    drought_tol: float = 2.8,          # Niinemets & Valladares 1 (very sensitive) .. 5 (very tolerant)
    waterlogging_tol: float = 1.8,     # Niinemets & Valladares 1 (very sensitive) .. 5 (very tolerant)
    habit: str = "deciduous",
    dbh_inches: float = 12.0,
    rootzone_disturbance: int = 0,     # 0..3
    et0_site_multiplier: float = 1.0,  # >1 for shade-adapted tree in exposed full sun; <1 for sheltered
    light_recovery_factor: float = 1.0,# <1 if sun-loving tree is deeply shaded (carbon deficit)
    topo_position: str = "unknown",    # ridge | slope | flat | depression
) -> Dict[str, Any]:
    """
    Steps chronologically month-by-month through up to 5 years of daily archive climate,
    maintaining fine-root reserve (1.0 = full health -> 0.15 = severe chronic decline).
    """
    if not daily_climate:
        return {
            "root_reserve_pct": 100.0,
            "chronic_root_debt_score": 0.0,
            "multi_year_events": [],
            "recent_event_summaries": [],
            "whiplash_flags": [],
        }

    # Group daily rows into (year, month) buckets
    monthly: Dict[tuple[int, int], dict] = defaultdict(
        lambda: {"p": 0.0, "et0": 0.0, "sm_r": [], "sm_s": [], "tmax": [], "tmin": [], "days": 0}
    )
    for row in daily_climate:
        try:
            dt = datetime.strptime(row["date"], "%Y-%m-%d")
        except Exception:
            continue
        b = monthly[(dt.year, dt.month)]
        if row.get("precip") is not None:
            b["p"] += float(row["precip"])
        if row.get("et0") is not None:
            b["et0"] += float(row["et0"])
        if row.get("soil_moisture_root") is not None:
            b["sm_r"].append(float(row["soil_moisture_root"]))
        if row.get("soil_moisture_surface") is not None:
            b["sm_s"].append(float(row["soil_moisture_surface"]))
        if row.get("tmax") is not None:
            b["tmax"].append(float(row["tmax"]))
        if row.get("tmin") is not None:
            b["tmin"].append(float(row["tmin"]))
        b["days"] += 1

    ordered_keys = sorted(monthly.keys())

    # Self-calibrate ERA5-Land root-zone soil moisture percentiles for THIS site
    growing_sm_vals = sorted(
        sum(monthly[k]["sm_r"]) / len(monthly[k]["sm_r"])
        for k in ordered_keys
        if 4 <= k[1] <= 10 and monthly[k]["sm_r"]
    )
    if len(growing_sm_vals) >= 6:
        site_sm_p15 = growing_sm_vals[max(0, int(0.15 * len(growing_sm_vals)) - 1)]
        site_sm_p85 = growing_sm_vals[min(len(growing_sm_vals) - 1, int(0.85 * len(growing_sm_vals)))]
    else:
        site_sm_p15 = 0.11
        site_sm_p85 = 0.25

    # Species sensitivity multipliers (1.0 = moderate, ~1.4 = very sensitive, ~0.6 = very tolerant)
    drought_sens = max(0.55, min(1.50, 1.55 - 0.20 * drought_tol))
    wet_sens = max(0.55, min(1.55, 1.50 - 0.22 * waterlogging_tol))

    aws_cm = soil.aws_0_100 if soil else 0.0
    sand_pct = soil.sand_pct if soil else 0.0
    drainage_cl = soil.drainage_class if soil else ""
    res_depth = soil.restrictive_depth_cm if soil else None

    soil_drought_mult = _aws_drought_factor(aws_cm, sand_pct)
    soil_wet_mult = _drainage_saturation_factor(drainage_cl, res_depth)

    # Topographic adjustment (from LiDAR TPI or manual)
    if topo_position == "ridge":
        soil_drought_mult *= 1.15
        soil_wet_mult *= 0.80
    elif topo_position == "depression":
        soil_drought_mult *= 0.85
        soil_wet_mult *= 1.30

    # Mature trees & disturbed rootzones recover fine-root mass more slowly
    age_recovery_mult = 0.78 if dbh_inches >= 24 else (0.90 if dbh_inches >= 14 else 1.05)
    disturb_recovery_mult = max(0.55, 1.0 - 0.14 * rootzone_disturbance)
    monthly_recovery_rate = 0.065 * age_recovery_mult * disturb_recovery_mult * light_recovery_factor

    root_reserve = 1.0
    raw_events: List[Dict[str, Any]] = []
    whiplash_flags: List[str] = []

    last_drought_idx: Optional[int] = None
    last_sat_idx: Optional[int] = None

    # Compute rolling 2-month water balance to catch multi-month droughts & wet stretches cleanly
    for idx, (yr, mo) in enumerate(ordered_keys):
        cur = monthly[(yr, mo)]
        if cur["days"] < 15:
            continue

        is_growing = 4 <= mo <= 10
        adj_et0 = cur["et0"] * et0_site_multiplier
        wb_1m = cur["p"] - adj_et0
        avg_sm_r = sum(cur["sm_r"]) / len(cur["sm_r"]) if cur["sm_r"] else None
        avg_tmax = sum(cur["tmax"]) / len(cur["tmax"]) if cur["tmax"] else 60.0

        # 2-month rolling balance
        if idx > 0:
            prev = monthly[ordered_keys[idx - 1]]
            wb_2m = wb_1m + (prev["p"] - prev["et0"] * et0_site_multiplier)
        else:
            wb_2m = wb_1m * 1.5

        event_hit = False

        # --- 1. Growing-season DROUGHT detection (requires net water deficit!) ---
        if is_growing and wb_1m < -0.5:
            drought_sev = 0.0
            sev_label = ""
            if wb_1m <= -3.0 or wb_2m <= -5.2 or (wb_1m <= -1.5 and avg_sm_r is not None and avg_sm_r <= site_sm_p15):
                drought_sev = 0.075
                sev_label = "Severe"
            elif wb_1m <= -2.0 or wb_2m <= -3.4:
                drought_sev = 0.042
                sev_label = "Moderate"

            if drought_sev > 0 and avg_tmax >= 82:
                drought_sev *= 1.12

            if drought_sev > 0:
                event_hit = True
                compound_mult = 1.0 + 0.85 * (1.0 - root_reserve)
                whiplash_note = ""
                if last_sat_idx is not None and (idx - last_sat_idx) <= 4:
                    compound_mult *= 1.25
                    whiplash_note = " (Wet→Dry whiplash on hypoxia-weakened roots)"
                    whiplash_flags.append(
                        f"{yr}-{mo:02d}: Wet→Dry whiplash amplified drought damage"
                    )

                frac_loss = min(0.28, drought_sev * drought_sens * soil_drought_mult * compound_mult)
                damage = root_reserve * frac_loss
                root_reserve = max(0.15, root_reserve - damage)
                last_drought_idx = idx
                raw_events.append(
                    {
                        "year": yr,
                        "month": mo,
                        "period": f"{yr}-{mo:02d}",
                        "type": "Drought",
                        "severity": sev_label,
                        "water_balance_in": round(wb_1m, 2),
                        "avg_sm_root": round(avg_sm_r, 3) if avg_sm_r is not None else None,
                        "damage_pct": round(damage * 100, 1),
                        "reserve_after_pct": round(root_reserve * 100, 1),
                        "note": (
                            f"{sev_label} drought (P-ET₀={wb_1m:+.1f}\""
                            + (f", root SM={avg_sm_r:.2f}" if avg_sm_r is not None else "")
                            + f"){whiplash_note}"
                        ),
                    }
                )

        # --- 2. Growing-season SATURATION / HYPOXIA detection (requires net water surplus!) ---
        if is_growing and not event_hit and wb_1m >= 2.4 and cur["p"] >= 5.5:
            sat_sev = 0.0
            sev_label = ""
            if wb_1m >= 4.2 or wb_2m >= 6.8 or cur["p"] >= 8.0:
                sat_sev = 0.062
                sev_label = "Severe"
            elif wb_1m >= 2.8 or (wb_2m >= 4.5 and (avg_sm_r is not None and avg_sm_r >= site_sm_p85)):
                sat_sev = 0.035
                sev_label = "Moderate"

            if sat_sev > 0:
                event_hit = True
                compound_mult = 1.0 + 0.75 * (1.0 - root_reserve)
                whiplash_note = ""
                if last_drought_idx is not None and (idx - last_drought_idx) <= 8:
                    compound_mult *= 1.20
                    whiplash_note = " (Dry→Wet root-rot / Phytophthora risk)"
                    whiplash_flags.append(
                        f"{yr}-{mo:02d}: Dry→Wet transition elevated root-rot risk"
                    )

                frac_loss = min(0.24, sat_sev * wet_sens * soil_wet_mult * compound_mult)
                damage = root_reserve * frac_loss
                root_reserve = max(0.15, root_reserve - damage)
                last_sat_idx = idx
                raw_events.append(
                    {
                        "year": yr,
                        "month": mo,
                        "period": f"{yr}-{mo:02d}",
                        "type": "Saturation",
                        "severity": sev_label,
                        "water_balance_in": round(wb_1m, 2),
                        "avg_sm_root": round(avg_sm_r, 3) if avg_sm_r is not None else None,
                        "damage_pct": round(damage * 100, 1),
                        "reserve_after_pct": round(root_reserve * 100, 1),
                        "note": (
                            f"{sev_label} root-zone saturation (P-ET₀={wb_1m:+.1f}\", rain={cur['p']:.1f}\""
                            + (f", root SM={avg_sm_r:.2f}" if avg_sm_r is not None else "")
                            + f"){whiplash_note}"
                        ),
                    }
                )

        # --- 3. Evergreen winter desiccation check (Dec-Feb dry freeze) ---
        if habit == "evergreen" and mo in (12, 1, 2) and not event_hit:
            avg_tmin = sum(cur["tmin"]) / len(cur["tmin"]) if cur["tmin"] else 30.0
            if avg_tmin < 22 and cur["p"] < 1.8 and (avg_sm_r is not None and avg_sm_r < 0.22):
                damage = 0.06 * drought_sens * (1.0 + 0.5 * (1.0 - root_reserve))
                root_reserve = max(0.15, root_reserve - damage)
                event_hit = True
                raw_events.append(
                    {
                        "year": yr,
                        "month": mo,
                        "period": f"{yr}-{mo:02d}",
                        "type": "Winter Desiccation",
                        "severity": "Moderate",
                        "water_balance_in": round(wb_1m, 2),
                        "avg_sm_root": round(avg_sm_r, 3) if avg_sm_r is not None else None,
                        "damage_pct": round(damage * 100, 1),
                        "reserve_after_pct": round(root_reserve * 100, 1),
                        "note": f"Evergreen winter desiccation stress (avg Tmin={avg_tmin:.0f}°F, low precip)",
                    }
                )

        # --- 4. Gradual fine-root recovery during benign growing months ---
        if is_growing and not event_hit and root_reserve < 1.0:
            root_reserve = min(1.0, root_reserve + (1.0 - root_reserve) * monthly_recovery_rate)

    # Collapse consecutive same-type monthly hits into readable multi-month seasonal episodes
    episodes: List[Dict[str, Any]] = []
    for ev in raw_events:
        if (
            episodes
            and episodes[-1]["type"] == ev["type"]
            and (
                (episodes[-1]["end_year"] == ev["year"] and ev["month"] - episodes[-1]["end_month"] <= 1)
                or (ev["year"] == episodes[-1]["end_year"] + 1 and episodes[-1]["end_month"] == 12 and ev["month"] == 1)
            )
        ):
            ep = episodes[-1]
            ep["end_year"] = ev["year"]
            ep["end_month"] = ev["month"]
            ep["period"] = f"{ep['start_period']} to {ev['period']}"
            ep["months"] += 1
            ep["water_balance_in"] = round(ep["water_balance_in"] + ev["water_balance_in"], 2)
            ep["damage_pct"] = round(ep["damage_pct"] + ev["damage_pct"], 1)
            ep["reserve_after_pct"] = ev["reserve_after_pct"]
            if ev["severity"] == "Severe":
                ep["severity"] = "Severe"
        else:
            episodes.append(
                {
                    "start_period": ev["period"],
                    "period": ev["period"],
                    "end_year": ev["year"],
                    "end_month": ev["month"],
                    "type": ev["type"],
                    "severity": ev["severity"],
                    "months": 1,
                    "water_balance_in": ev["water_balance_in"],
                    "avg_sm_root": ev["avg_sm_root"],
                    "damage_pct": ev["damage_pct"],
                    "reserve_after_pct": ev["reserve_after_pct"],
                    "note": ev["note"],
                }
            )

    # Map remaining root-reserve debt (0..0.85) onto a 0..10 chronic root debt score
    debt = 1.0 - root_reserve
    chronic_debt_score = round(min(10.0, (debt / 0.70) * 10.0), 1)

    summaries = [
        f"{ep['period']}: {ep['severity']} {ep['type']} "
        f"({ep['months']}mo, P-ET₀={ep['water_balance_in']:+.1f}\", "
        f"root reserve → {ep['reserve_after_pct']:.0f}%)"
        for ep in reversed(episodes[-8:])
    ]

    return {
        "root_reserve_pct": round(root_reserve * 100.0, 1),
        "chronic_root_debt_score": chronic_debt_score,
        "multi_year_events": list(reversed(episodes[-10:])),
        "recent_event_summaries": summaries,
        "whiplash_flags": whiplash_flags[-5:],
    }
