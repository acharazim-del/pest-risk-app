"""
Property Pin Map, Field Photo, EXIF GPS/Compass, and Sky-View Storage.

Handles CRUD for saved property tree/site pins, safe image uploads (magic-byte verified,
UUID filenames), pure-Python JPEG EXIF GPS/bearing parsing, and uncalibrated upward
sky-view open-sky % estimation for comparing against 2023 CT ECO LiDAR.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import struct
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .database import get_db

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "data" / "uploads"
MAX_UPLOAD_BYTES = 12 * 1024 * 1024  # 12 MB
SAFE_FILENAME_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|jpeg|png|webp)$")

VALID_DELTA_TYPES = {
    "none",
    "removed_tree",
    "added_tree",
    "grade_fill",
    "grade_cut",
    "crown_pruned",
}
VALID_PHOTO_TYPES = {
    "general",
    "trunk_flare",
    "canopy",
    "site_grade",
    "pest_symptom",
    "sky_view",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def detect_image_ext(data: bytes) -> Optional[str]:
    """Validates image magic bytes; returns safe file extension or None."""
    if len(data) < 12:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def extract_exif_gps(data: bytes) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """
    Lightweight EXIF GPS extractor (returns lat, lon, compass_bearing_deg).
    Tries Pillow first if installed; falls back cleanly to (None, None, None).
    """
    try:
        import io
        from PIL import Image, ExifTags

        img = Image.open(io.BytesIO(data))
        exif = img.getexif()
        if not exif:
            return None, None, None

        # GPS IFD tag is 34853 (0x8825)
        gps_ifd = exif.get_ifd(34853) if hasattr(exif, "get_ifd") else None
        if not gps_ifd:
            return None, None, None

        def _rat(v):
            if hasattr(v, "numerator") and hasattr(v, "denominator"):
                return float(v.numerator) / float(v.denominator) if v.denominator else 0.0
            if isinstance(v, tuple) and len(v) == 2:
                return float(v[0]) / float(v[1]) if v[1] else 0.0
            return float(v)

        def _dms_to_dd(dms, ref):
            dd = _rat(dms[0]) + _rat(dms[1]) / 60.0 + _rat(dms[2]) / 3600.0
            if str(ref).upper() in ("S", "W"):
                dd = -dd
            return round(dd, 6)

        lat = _dms_to_dd(gps_ifd[2], gps_ifd[1]) if 1 in gps_ifd and 2 in gps_ifd else None
        lon = _dms_to_dd(gps_ifd[4], gps_ifd[3]) if 3 in gps_ifd and 4 in gps_ifd else None
        bearing = round(_rat(gps_ifd[17]), 1) if 17 in gps_ifd else None
        return lat, lon, bearing
    except Exception:
        return None, None, None


def estimate_sky_view_open_pct(data: bytes) -> Optional[float]:
    """
    Uncalibrated open-sky fraction estimator for upward sky-view photos
    (camera pointed straight up, phone top toward north).
    Samples a circular aperture in the image and classifies bright/blue sky pixels
    versus dark foliage/branches. Clearly labeled uncalibrated in reports.
    """
    try:
        import io
        from PIL import Image

        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((240, 240))
        w, h = img.size
        cx, cy = w / 2.0, h / 2.0
        r2 = (min(w, h) * 0.46) ** 2
        px = img.load()

        total = 0
        sky = 0
        for y in range(h):
            dy2 = (y - cy) ** 2
            for x in range(w):
                if (x - cx) ** 2 + dy2 > r2:
                    continue
                total += 1
                r, g, b = px[x, y]
                # Sky pixel heuristic: either bright overcast sky (high luminance, low green excess)
                # or clear blue sky (blue channel dominates red/green and moderately bright)
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                is_blue_sky = b >= 120 and (b - r) >= 18 and (b >= g - 5)
                is_bright_overcast = lum >= 185 and (g - r) < 20
                if is_blue_sky or is_bright_overcast:
                    sky += 1

        if total == 0:
            return None
        return round((sky / total) * 100.0, 1)
    except Exception as e:
        logger.debug("Sky-view analysis skipped (Pillow unavailable or decode error): %s", e)
        return None


def _hydrate_pin(row_dict: Dict[str, Any], photos: List[Dict[str, Any]]) -> Dict[str, Any]:
    out = dict(row_dict)
    for jkey, target in (("lidar_json", "lidar_profile"), ("last_assessment_json", "last_assessment")):
        raw = out.pop(jkey, None)
        if raw:
            try:
                out[target] = json.loads(raw)
            except Exception:
                out[target] = None
        else:
            out[target] = None
    out["photos"] = photos
    return out


def list_pins() -> List[Dict[str, Any]]:
    conn = get_db()
    try:
        cur = conn.cursor()
        pin_rows = [dict(r) for r in cur.execute("SELECT * FROM property_pins ORDER BY id DESC").fetchall()]
        photo_rows = [dict(r) for r in cur.execute("SELECT * FROM pin_photos ORDER BY id DESC").fetchall()]
    finally:
        conn.close()

    by_pin: Dict[int, List[Dict[str, Any]]] = {}
    for ph in photo_rows:
        ph["url"] = f"/api/uploads/{ph['filename']}"
        by_pin.setdefault(ph["pin_id"], []).append(ph)

    return [_hydrate_pin(p, by_pin.get(p["id"], [])) for p in pin_rows]


def get_pin(pin_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db()
    try:
        cur = conn.cursor()
        row = cur.execute("SELECT * FROM property_pins WHERE id = ?", (pin_id,)).fetchone()
        if not row:
            return None
        photos = [
            dict(r)
            for r in cur.execute(
                "SELECT * FROM pin_photos WHERE pin_id = ? ORDER BY id DESC", (pin_id,)
            ).fetchall()
        ]
    finally:
        conn.close()

    for ph in photos:
        ph["url"] = f"/api/uploads/{ph['filename']}"
    return _hydrate_pin(dict(row), photos)


def create_pin(payload: Dict[str, Any]) -> Dict[str, Any]:
    now = _now_iso()
    delta_type = str(payload.get("delta_type", "none"))
    if delta_type not in VALID_DELTA_TYPES:
        delta_type = "none"

    lidar_profile = payload.get("lidar_profile")
    lidar_json = json.dumps(lidar_profile) if lidar_profile else None

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO property_pins (
                label, species, dbh, height, spread, condition, lat, lon,
                roadway, structure, roots,
                sun_exposure, canopy_position, topo_position,
                lidar_sun_hours_season, lidar_open_sky_pct,
                lidar_tree_height_ft, lidar_neighbor_max_ft, lidar_tpi_m,
                delta_type, delta_notes, notes, lidar_json,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(payload.get("label") or payload.get("species") or "Tree Pin").strip(),
                str(payload.get("species") or "White Oak").strip(),
                float(payload.get("dbh", 12.0)),
                float(payload.get("height", 35.0)),
                float(payload.get("spread", 25.0)),
                max(1, min(5, int(payload.get("condition", 3)))),
                float(payload["lat"]),
                float(payload["lon"]),
                max(0, min(3, int(payload.get("roadway", 0)))),
                max(0, min(3, int(payload.get("structure", 0)))),
                max(0, min(3, int(payload.get("roots", 0)))),
                str(payload.get("sun_exposure", "unknown")),
                str(payload.get("canopy_position", "unknown")),
                str(payload.get("topo_position", "unknown")),
                _opt_f(payload.get("lidar_sun_hours_season")),
                _opt_f(payload.get("lidar_open_sky_pct")),
                _opt_f(payload.get("lidar_tree_height_ft")),
                _opt_f(payload.get("lidar_neighbor_max_ft")),
                _opt_f(payload.get("lidar_tpi_m")),
                delta_type,
                str(payload.get("delta_notes", "")),
                str(payload.get("notes", "")),
                lidar_json,
                now,
                now,
            ),
        )
        pin_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    return get_pin(pin_id)


def update_pin(pin_id: int, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    existing = get_pin(pin_id)
    if not existing:
        return None

    delta_type = str(payload.get("delta_type", existing["delta_type"]))
    if delta_type not in VALID_DELTA_TYPES:
        delta_type = existing["delta_type"]

    now = _now_iso()
    conn = get_db()
    try:
        conn.execute(
            """
            UPDATE property_pins SET
                label = ?, species = ?, dbh = ?, height = ?, spread = ?, condition = ?,
                lat = ?, lon = ?, roadway = ?, structure = ?, roots = ?,
                sun_exposure = ?, canopy_position = ?, topo_position = ?,
                lidar_sun_hours_season = ?, lidar_open_sky_pct = ?,
                lidar_tree_height_ft = ?, lidar_neighbor_max_ft = ?, lidar_tpi_m = ?,
                delta_type = ?, delta_notes = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                str(payload.get("label", existing["label"])).strip(),
                str(payload.get("species", existing["species"])).strip(),
                float(payload.get("dbh", existing["dbh"])),
                float(payload.get("height", existing["height"])),
                float(payload.get("spread", existing["spread"])),
                max(1, min(5, int(payload.get("condition", existing["condition"])))),
                float(payload.get("lat", existing["lat"])),
                float(payload.get("lon", existing["lon"])),
                max(0, min(3, int(payload.get("roadway", existing["roadway"])))),
                max(0, min(3, int(payload.get("structure", existing["structure"])))),
                max(0, min(3, int(payload.get("roots", existing["roots"])))),
                str(payload.get("sun_exposure", existing["sun_exposure"])),
                str(payload.get("canopy_position", existing["canopy_position"])),
                str(payload.get("topo_position", existing["topo_position"])),
                _opt_f(payload.get("lidar_sun_hours_season", existing["lidar_sun_hours_season"])),
                _opt_f(payload.get("lidar_open_sky_pct", existing["lidar_open_sky_pct"])),
                _opt_f(payload.get("lidar_tree_height_ft", existing["lidar_tree_height_ft"])),
                _opt_f(payload.get("lidar_neighbor_max_ft", existing["lidar_neighbor_max_ft"])),
                _opt_f(payload.get("lidar_tpi_m", existing["lidar_tpi_m"])),
                delta_type,
                str(payload.get("delta_notes", existing["delta_notes"])),
                str(payload.get("notes", existing["notes"])),
                now,
                pin_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return get_pin(pin_id)


def save_pin_assessment(pin_id: int, assessment_payload: Dict[str, Any]) -> None:
    conn = get_db()
    try:
        conn.execute(
            "UPDATE property_pins SET last_assessment_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(assessment_payload), _now_iso(), pin_id),
        )
        conn.commit()
    finally:
        conn.close()


def delete_pin(pin_id: int) -> bool:
    pin = get_pin(pin_id)
    if not pin:
        return False
    for ph in pin.get("photos", []):
        fpath = UPLOAD_DIR / ph["filename"]
        if fpath.exists() and SAFE_FILENAME_RE.match(ph["filename"]):
            try:
                fpath.unlink()
            except OSError:
                pass
    conn = get_db()
    try:
        conn.execute("DELETE FROM pin_photos WHERE pin_id = ?", (pin_id,))
        conn.execute("DELETE FROM property_pins WHERE id = ?", (pin_id,))
        conn.commit()
    finally:
        conn.close()
    return True


def add_pin_photo(
    pin_id: int,
    file_bytes: bytes,
    original_name: str,
    photo_type: str = "general",
    caption: str = "",
) -> Dict[str, Any]:
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("Image exceeds 12 MB size limit.")
    ext = detect_image_ext(file_bytes)
    if not ext:
        raise ValueError("Unsupported file type (JPEG, PNG, or WEBP required).")
    if photo_type not in VALID_PHOTO_TYPES:
        photo_type = "general"

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}.{ext}"
    (UPLOAD_DIR / safe_name).write_bytes(file_bytes)

    exif_lat, exif_lon, exif_bearing = extract_exif_gps(file_bytes)
    sky_open_pct = estimate_sky_view_open_pct(file_bytes) if photo_type == "sky_view" else None

    now = _now_iso()
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO pin_photos (
                pin_id, photo_type, filename, original_name, caption,
                exif_lat, exif_lon, exif_bearing, sky_open_pct, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pin_id,
                photo_type,
                safe_name,
                os.path.basename(original_name or "")[:120],
                str(caption or "")[:300],
                exif_lat,
                exif_lon,
                exif_bearing,
                sky_open_pct,
                now,
            ),
        )
        photo_id = cur.lastrowid

        # If a sky-view photo succeeded, also update the pin's open-sky % estimate!
        if sky_open_pct is not None:
            cur.execute(
                "UPDATE property_pins SET lidar_open_sky_pct = ?, updated_at = ? WHERE id = ?",
                (sky_open_pct, now, pin_id),
            )
        conn.commit()
    finally:
        conn.close()

    return {
        "id": photo_id,
        "pin_id": pin_id,
        "photo_type": photo_type,
        "filename": safe_name,
        "url": f"/api/uploads/{safe_name}",
        "caption": caption,
        "exif_lat": exif_lat,
        "exif_lon": exif_lon,
        "exif_bearing": exif_bearing,
        "sky_open_pct": sky_open_pct,
        "created_at": now,
    }


def _opt_f(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    return float(val)
