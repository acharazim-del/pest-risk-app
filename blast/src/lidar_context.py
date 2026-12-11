"""
CT LiDAR & Shade Study Context Adapter.

Bridges Andy's CT 2023 QL1 LiDAR shade-study pipeline (`shade_study.py` / `light3d.py`)
into the Tree Risk Assessor. Supports two workflows:

1. Pre-computed Shade Study import: reads direct-sun hours / open-sky % from a
   `spots.csv` or JSON summary produced by `shade_study.py` / `run_zones3d.py`.
2. On-demand single-point CT LiDAR lookup (optional): when geospatial libraries
   (`laspy[lazrs]`, `numpy`, `scipy`, `pyproj`, `pvlib`) are installed, downloads and
   caches the single covering 2023 CT ECO / NOAA Digital Coast LAZ tile for `(lat, lon)`
   and extracts ONLY the local tree metrics (much faster than a full-property raster):
     - Tree canopy height at `(lat, lon)` (ft)
     - Surrounding max canopy height within 15 m (ft) -> Canopy Competition Class
     - Bare-earth Topographic Position Index (TPI, m) -> ridge / slope / flat / depression
     - Growing-season direct-sun hours (Scenario A leaf-off & Scenario B solid-crown)
"""
from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Dict, Optional

from .data_models import ContextFactors


def classify_sun_exposure(
    sun_hours_season: Optional[float], open_sky_pct: Optional[float] = None
) -> str:
    """Classify sun exposure from growing-season average direct-sun hours or % open sky."""
    if sun_hours_season is not None:
        if sun_hours_season >= 6.5:
            return "full_sun"
        if sun_hours_season >= 3.5:
            return "part_shade"
        return "deep_shade"
    if open_sky_pct is not None:
        if open_sky_pct >= 60.0:
            return "full_sun"
        if open_sky_pct >= 25.0:
            return "part_shade"
        return "deep_shade"
    return "unknown"


def classify_canopy_position(
    tree_height_ft: Optional[float], neighbor_max_ft: Optional[float]
) -> str:
    """Infer crown class (open_grown / dominant / codominant / suppressed) from CHM heights."""
    if tree_height_ft is None or tree_height_ft <= 0:
        return "unknown"
    if neighbor_max_ft is None or neighbor_max_ft < 6.0:
        return "open_grown"
    ratio = tree_height_ft / neighbor_max_ft
    if ratio >= 1.15:
        return "dominant"
    if ratio >= 0.85:
        return "codominant"
    return "suppressed"


def classify_topo_position(tpi_m: Optional[float]) -> str:
    """Classify local drainage micro-topography from 0.5m bare-earth TPI (meters vs 20m neighborhood)."""
    if tpi_m is None:
        return "unknown"
    if tpi_m >= 0.6:
        return "ridge"
    if tpi_m <= -0.5:
        return "depression"
    if abs(tpi_m) >= 0.25:
        return "slope"
    return "flat"


def load_shade_study_spot(
    csv_path: str | Path, lat: float, lon: float, max_dist_m: float = 15.0
) -> Optional[Dict[str, float]]:
    """
    Look up the nearest pre-computed spot in a `shade_study.py` output CSV
    (columns: lat, lon, season_a / season_b / open_sky_pct).
    """
    path = Path(csv_path)
    if not path.exists():
        return None
    best = None
    best_dist = float("inf")
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                rlat = float(row.get("lat") or row.get("latitude"))
                rlon = float(row.get("lon") or row.get("longitude"))
            except (TypeError, ValueError):
                continue
            dlat = (rlat - lat) * 111_320.0
            dlon = (rlon - lon) * 111_320.0 * math.cos(math.radians(lat))
            dist = math.hypot(dlat, dlon)
            if dist < best_dist and dist <= max_dist_m:
                best_dist = dist
                best = row

    if not best:
        return None

    out: Dict[str, float] = {"distance_m": round(best_dist, 1)}
    for key_pair in [
        ("season_b", "sun_hours_solid"),
        ("season_a", "sun_hours_leafoff"),
        ("open_sky_pct", "open_sky_pct"),
    ]:
        if best.get(key_pair[0]):
            try:
                out[key_pair[1]] = float(best[key_pair[0]])
            except ValueError:
                pass
    if "sun_hours_solid" in out and "sun_hours_leafoff" in out:
        out["sun_hours_mid"] = round(
            0.5 * (out["sun_hours_solid"] + out["sun_hours_leafoff"]), 2
        )
    elif "sun_hours_solid" in out:
        out["sun_hours_mid"] = out["sun_hours_solid"]
    return out


def compute_site_light_and_competition_modifiers(
    ctx: ContextFactors,
    shade_tol: float = 3.0,   # Niinemets & Valladares 1 (intolerant/full sun) .. 5 (very shade-tolerant)
) -> Dict[str, object]:
    """
    Translates manual or LiDAR-derived sun exposure, canopy competition, and topographic
    position into quantitative physiological modifiers for the tree risk engine:
      - `et0_multiplier`: scales local transpirational demand (sun-exposed understory trees dry faster)
      - `recovery_multiplier`: scales fine-root / NSC recovery speed (shaded sun-lovers starve)
      - `wind_multiplier`: scales structural wind load (open-grown/dominant vs sheltered)
      - `chronic_light_penalty`: 0..2.5 direct stress points for severe light/competition mismatch
      - `notes`: plain-language arboricultural explanations
    """
    sun = ctx.sun_exposure
    if sun == "unknown":
        sun = classify_sun_exposure(ctx.lidar_sun_hours_season, ctx.lidar_open_sky_pct)

    pos = ctx.canopy_position
    if pos == "unknown":
        pos = classify_canopy_position(ctx.lidar_tree_height_ft, ctx.lidar_neighbor_max_ft)

    topo = ctx.topo_position
    if topo == "unknown":
        topo = classify_topo_position(ctx.lidar_tpi_m)

    et0_mult = 1.0
    recovery_mult = 1.0
    wind_mult = 1.0
    light_penalty = 0.0
    notes = []

    # 1. Sun exposure vs species shade tolerance (Niinemets & Valladares 1..5)
    if sun == "deep_shade":
        et0_mult *= 0.85
        if shade_tol <= 2.4:
            recovery_mult *= 0.65
            light_penalty += 2.0
            notes.append(
                f"Light Deficit: sun-demanding species (shade tol {shade_tol:.1f}/5) in deep shade "
                f"→ low carbon reserves & impaired fine-root recovery"
            )
        elif shade_tol <= 3.3:
            recovery_mult *= 0.82
            light_penalty += 0.8
            notes.append(
                f"Suboptimal Light: intermediate species in deep shade (slower root recovery)"
            )
        else:
            notes.append("Site Light Match: shade-tolerant species well suited to shaded microclimate")
    elif sun == "full_sun":
        if shade_tol >= 4.2:
            # Understory-adapted species (Hemlock, Dogwood, Sugar Maple, Beech) in full sun
            et0_mult *= 1.18
            light_penalty += 0.8
            notes.append(
                f"High Solar Load: shade-adapted species (shade tol {shade_tol:.1f}/5) in full sun "
                f"→ +18% transpirational demand & elevated drought/scorch vulnerability"
            )
        else:
            et0_mult *= 1.05
            notes.append("Site Light Match: full sun supports strong photosynthetic carbon reserves")
    elif sun == "part_shade":
        notes.append("Partial sun/shade: balanced evaporative demand and light availability")

    # 2. Canopy competition / wind exposure
    if pos == "suppressed":
        recovery_mult *= 0.78
        wind_mult *= 0.75
        light_penalty += 1.0
        notes.append(
            "Canopy Competition (Suppressed): overtopped by taller neighbors → light & root competition"
        )
    elif pos == "codominant":
        wind_mult *= 0.90
        notes.append("Canopy Position (Codominant): moderate crown/root competition, partial wind shelter")
    elif pos == "dominant":
        wind_mult *= 1.15
        notes.append("Canopy Position (Dominant): full sun access, elevated upper-crown wind exposure")
    elif pos == "open_grown":
        wind_mult *= 1.25
        notes.append("Canopy Position (Open-Grown): no neighbor wind shelter (+25% wind load)")

    # 3. Micro-topography (from LiDAR bare-earth TPI or manual)
    if topo == "ridge":
        notes.append("Topography (Ridge/Upper Slope): sheds runoff → higher drought stress, low flood risk")
    elif topo == "depression":
        notes.append("Topography (Depression/Toe-Slope): collects runoff → elevated root hypoxia/saturation risk")

    if ctx.lidar_sun_hours_season is not None:
        notes.append(
            f"LiDAR Direct Sun: {ctx.lidar_sun_hours_season:.1f} hrs/day growing-season average"
        )

    return {
        "sun_exposure": sun,
        "canopy_position": pos,
        "topo_position": topo,
        "et0_multiplier": round(et0_mult, 3),
        "recovery_multiplier": round(recovery_mult, 3),
        "wind_multiplier": round(wind_mult, 3),
        "chronic_light_penalty": round(light_penalty, 2),
        "notes": notes,
    }


def lidar_dependencies_available() -> bool:
    """Returns True if optional CT LiDAR point-cloud libraries are installed."""
    try:
        import laspy  # noqa: F401
        import numpy  # noqa: F401
        import pvlib  # noqa: F401
        import pyproj  # noqa: F401
        import scipy  # noqa: F401
        return True
    except ImportError:
        return False
