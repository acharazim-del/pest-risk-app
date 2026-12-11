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
import json
import logging
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from .data_models import ContextFactors

logger = logging.getLogger(__name__)

CT_ECO_DSM_URL = "https://cteco.uconn.edu/ctraster/rest/services/elevation/MaxSurfaceHeight_2023/ImageServer/getSamples"
CT_ECO_DEM_URL = "https://cteco.uconn.edu/ctraster/rest/services/elevation/Statewide2023/ImageServer/getSamples"
FT_PER_M = 3.28084


def _offset_latlon(lat: float, lon: float, dist_m: float, bearing_deg: float) -> tuple[float, float]:
    rad = math.radians(bearing_deg)
    dlat = (dist_m * math.cos(rad)) / 111_320.0
    dlon = (dist_m * math.sin(rad)) / (111_320.0 * math.cos(math.radians(lat)))
    return lat + dlat, lon + dlon


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val == "" or str(val).lower() == "nodata":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def fetch_ct_eco_lidar_profile(lat: float, lon: float) -> Dict[str, Any]:
    """
    Queries CT ECO 2023 Statewide QL1 LiDAR ImageServers (MaxSurfaceHeight_2023 DSM
    and Statewide2023 Bare-Earth DEM) using two fast batch /getSamples calls (~1 s).

    Extracts at `(lat, lon)`:
      - ground_elev_ft, dsm_elev_ft, tree_height_ft
      - neighbor_max_ft & canopy_position (open_grown / dominant / codominant / suppressed)
      - tpi_m & topo_position (ridge / slope / flat / depression)
      - estimated growing-season direct-sun hours & open_sky_pct from 2023 horizon angles
        (explicitly labeled as a 2023 leaf-off LiDAR horizon estimate)
    """
    lat_f = float(lat)
    lon_f = float(lon)
    if not (40.9 <= lat_f <= 42.1 and -73.8 <= lon_f <= -71.7):
        return {
            "available": False,
            "reason": "Coordinates are outside Connecticut CT ECO 2023 LiDAR coverage.",
        }

    # Build multipoint ring:
    # [0] center
    # [1..8] 8 compass bearings at 12 m (~39 ft)
    # [9..16] 8 compass bearings at 25 m (~82 ft)
    # [17..21] southern arc (E, SE, S, SW, W) at 45 m (~148 ft) for tall-tree shadows
    bearings_8 = [0, 45, 90, 135, 180, 225, 270, 315]
    bearings_south = [90, 135, 180, 225, 270]

    pts_meta: List[tuple[str, float, float, float, float]] = [("center", 0.0, 0.0, lat_f, lon_f)]
    for b in bearings_8:
        plat, plon = _offset_latlon(lat_f, lon_f, 12.0, b)
        pts_meta.append(("ring12", 12.0, float(b), plat, plon))
    for b in bearings_8:
        plat, plon = _offset_latlon(lat_f, lon_f, 25.0, b)
        pts_meta.append(("ring25", 25.0, float(b), plat, plon))
    for b in bearings_south:
        plat, plon = _offset_latlon(lat_f, lon_f, 45.0, b)
        pts_meta.append(("ring45", 45.0, float(b), plat, plon))

    mp_geom = json.dumps(
        {
            "points": [[p[4], p[3]] for p in pts_meta],
            "spatialReference": {"wkid": 4326},
        }
    )
    params = {
        "geometry": mp_geom,
        "geometryType": "esriGeometryMultipoint",
        "returnFirstValueOnly": "true",
        "f": "json",
    }

    try:
        r_dsm = requests.get(CT_ECO_DSM_URL, params=params, timeout=12)
        r_dem = requests.get(CT_ECO_DEM_URL, params=params, timeout=12)
        r_dsm.raise_for_status()
        r_dem.raise_for_status()
        dsm_samples = r_dsm.json().get("samples", [])
        dem_samples = r_dem.json().get("samples", [])
    except Exception as e:
        logger.warning("CT ECO LiDAR batch query failed: %s", e)
        return {"available": False, "reason": "CT ECO LiDAR service temporarily unavailable."}

    if not dsm_samples or not dem_samples:
        return {"available": False, "reason": "No LiDAR samples returned for this location."}

    dsm_vals = [_safe_float(s.get("value")) for s in dsm_samples]
    dem_vals = [_safe_float(s.get("value")) for s in dem_samples]

    c_dsm = dsm_vals[0] if dsm_vals else None
    c_dem = dem_vals[0] if dem_vals else None
    if c_dsm is None or c_dem is None:
        return {"available": False, "reason": "NoData returned at this coordinate."}

    tree_h_ft = max(0.0, round(c_dsm - c_dem, 1))

    # Neighbor canopy heights (12m + 25m rings) & Bare-earth TPI (25m ring)
    neighbor_heights: List[float] = []
    ring_dems: List[float] = []
    # Horizon obstruction angle per compass bearing (degrees above 5 ft eye/crown-base height)
    horizon_by_bearing: Dict[int, float] = {b: 0.0 for b in bearings_8}

    eval_z_ft = c_dem + 5.0
    n_samples = min(len(pts_meta), len(dsm_vals), len(dem_vals))
    for i in range(1, n_samples):
        tag, dist_m, brg, _, _ = pts_meta[i]
        dsm_i, dem_i = dsm_vals[i], dem_vals[i]
        if dsm_i is None or dem_i is None:
            continue
        chm_i = max(0.0, dsm_i - dem_i)
        if tag in ("ring12", "ring25"):
            neighbor_heights.append(chm_i)
        if tag == "ring25":
            ring_dems.append(dem_i)

        dist_ft = dist_m * FT_PER_M
        elev_diff_ft = dsm_i - eval_z_ft
        angle_deg = math.degrees(math.atan2(max(0.0, elev_diff_ft), dist_ft))
        b_int = int(brg)
        if angle_deg > horizon_by_bearing.get(b_int, 0.0):
            horizon_by_bearing[b_int] = angle_deg

    neighbor_max_ft = round(max(neighbor_heights), 1) if neighbor_heights else 0.0
    tpi_ft = (c_dem - (sum(ring_dems) / len(ring_dems))) if ring_dems else 0.0
    tpi_m = round(tpi_ft / FT_PER_M, 2)

    # Estimate growing-season (Apr-Oct) direct-sun hours & open-sky % at 41.5°N
    # Representative hourly sun altitude & azimuth slots across a CT growing-season day
    # (7am to 7pm solar time; 12 hourly slots across E -> SE -> S -> SW -> W)
    solar_slots = [
        (90, 18.0), (90, 30.0), (135, 42.0), (135, 53.0),
        (180, 61.0), (180, 65.0), (180, 61.0), (225, 53.0),
        (225, 42.0), (270, 30.0), (270, 18.0),
    ]
    sunlit_hrs = 0.0
    for az, alt in solar_slots:
        obstr = horizon_by_bearing.get(az, 0.0)
        if alt > obstr + 3.0:
            sunlit_hrs += 1.0
        elif alt > obstr - 3.0:
            sunlit_hrs += 0.5

    # If point itself sits under a tall canopy (>18 ft overhead), direct ground/understory sun is further reduced
    overhead_canopy = tree_h_ft >= 18.0
    if overhead_canopy:
        sunlit_hrs_ground = round(sunlit_hrs * 0.45, 1)
    else:
        sunlit_hrs_ground = round(sunlit_hrs, 1)

    # Sky view factor approximation from 8-direction horizon angles: SVF ≈ mean(cos²(h))
    svf = sum(math.cos(math.radians(min(85.0, a))) ** 2 for a in horizon_by_bearing.values()) / len(
        horizon_by_bearing
    )
    if overhead_canopy:
        svf *= 0.55
    open_sky_pct = round(svf * 100.0, 1)

    canopy_pos = classify_canopy_position(tree_h_ft if tree_h_ft >= 8.0 else None, neighbor_max_ft)
    topo_pos = classify_topo_position(tpi_m)
    sun_exp = classify_sun_exposure(sunlit_hrs_ground, open_sky_pct)

    return {
        "available": True,
        "source": "CT ECO 2023 Statewide QL1 LiDAR (MaxSurfaceHeight_2023 & Statewide2023)",
        "caveat": "2023 spring leaf-off LiDAR snapshot; verify removals/plantings/grade changes via field photos or delta overrides.",
        "ground_elev_ft": round(c_dem, 1),
        "dsm_elev_ft": round(c_dsm, 1),
        "tree_height_ft": tree_h_ft,
        "neighbor_max_ft": neighbor_max_ft,
        "tpi_m": tpi_m,
        "sun_hours_season_est": sunlit_hrs_ground,
        "open_sky_pct_est": open_sky_pct,
        "sun_exposure": sun_exp,
        "canopy_position": canopy_pos,
        "topo_position": topo_pos,
        "horizon_deg": {str(k): round(v, 1) for k, v in horizon_by_bearing.items()},
    }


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
