"""
Regional Pest Surveillance & Alert Monitor (CT / Southern New England).

Aggregates verified public university, state, and citizen-science surveillance signals
and caches them in SQLite (`regional_alerts`) with a 24-hour TTL:
  1. UMass Extension Landscape Message (latest weekly/biweekly Southern New England scouting report)
  2. iNaturalist Connecticut API (place_id=49) — year-over-year CT observation velocity vs 3-year baseline
  3. CT CAES Mosquito Trapping & Arbovirus Surveillance Program — latest statewide testing summary link
  4. Multi-year local biocontrol/winter carryover (`outbreak_memory.py`)

Separates Weather/Phenology Timing Risk from Regional Outbreak Pressure.
"""
from __future__ import annotations

import html as html_lib
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests

from .database import get_db
from .outbreak_memory import get_all_biocontrol_carryover

logger = logging.getLogger(__name__)

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SECT-PestRisk/1.0)"}
CACHE_TTL_HOURS = 24

UMASS_INDEX_URL = "https://www.umass.edu/agriculture-food-environment/landscape/landscape-message"
CAES_MOSQUITO_URL = (
    "https://portal.ct.gov/CAES/Mosquito-Testing/Introductory/"
    "State-of-Connecticut-Mosquito-Trapping-and-Arbovirus-Testing-Program"
)
INAT_API_URL = "https://api.inaturalist.org/v1/observations"
CT_PLACE_ID = 49  # Connecticut in iNaturalist

# Keyword patterns for matching UMass Landscape Message scouting notes -> pest_id
UMASS_PEST_KEYWORDS: Dict[str, List[str]] = {
    "winter_moth": [r"winter moth", r"operophtera brumata"],
    "spongy_moth": [r"spongy moth", r"gypsy moth", r"lymantria dispar"],
    "bagworm": [r"bagworm", r"thyridopteryx"],
    "prunicola_scale": [r"white prunicola scale", r"prunicola scale", r"pseudaulacaspis prunicola"],
    "magnolia_scale": [r"magnolia scale", r"neolecanium"],
    "cottony_maple_leaf_scale": [r"cottony maple leaf scale", r"pulvinaria acericola"],
    "cottony_maple_scale": [r"cottony maple scale", r"pulvinaria innumerabilis"],
    "japanese_maple_scale": [r"japanese maple scale", r"lopholeucaspis"],
    "hemlock_elongate_scale": [r"elongate hemlock scale", r"fiorinia externa"],
    "hemlock_woolly_adelgid": [r"hemlock woolly adelgid", r"adelges tsugae"],
    "euonymus_scale": [r"euonymus scale", r"unaspis euonymi"],
    "spruce_spider_mite": [r"spruce spider mite", r"oligonychus ununguis"],
    "beech_leaf_disease": [r"beech leaf disease", r"litylenchus"],
    "beech_bark_disease": [r"beech bark disease", r"beech scale", r"cryptococcus fagisuga"],
    "boxwood_blight": [r"boxwood blight", r"calonectria pseudonaviculata"],
    "apple_scab": [r"apple scab", r"venturia inaequalis"],
    "cedar_apple_rust": [r"cedar[- ]apple rust", r"gymnosporangium"],
    "dogwood_anthracnose": [r"dogwood anthracnose", r"discula destructiva"],
    "powdery_mildew": [r"powdery mildew"],
    "red_thread": [r"red thread", r"laetisaria"],
    "dollar_spot": [r"dollar spot", r"clarireedia"],
    "brown_patch": [r"brown patch", r"rhizoctonia"],
    "summer_patch": [r"summer patch"],
    "white_grub": [r"white grub", r"japanese beetle", r"oriental beetle", r"asiatic garden beetle"],
    "chinch_bug": [r"chinch bug"],
    "tick": [r"deer tick", r"black[- ]?legged tick", r"ixodes scapularis", r"dog tick"],
    "mosquito": [r"mosquito"],
}

# Visual / well-reported taxa for CT iNaturalist year-over-year sighting velocity
INAT_TAXA: Dict[str, str] = {
    "spongy_moth": "Lymantria dispar",
    "bagworm": "Thyridopteryx ephemeraeformis",
    "beech_leaf_disease": "Litylenchus crenatae",
    "winter_moth": "Operophtera brumata",
    "hemlock_woolly_adelgid": "Adelges tsugae",
    "magnolia_scale": "Neolecanium cornuparvum",
    "white_grub": "Popillia japonica",
    "tick": "Ixodes scapularis",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip_html(raw: str) -> str:
    # Remove script/style blocks first
    clean = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    clean = re.sub(r"<[^>]+>", " ", clean)
    clean = html_lib.unescape(clean)
    return re.sub(r"\s+", " ", clean).strip()


def _extract_snippet(text: str, pattern: str, radius: int = 160) -> Optional[str]:
    m = re.search(pattern, text, re.I)
    if not m:
        return None
    start = max(0, m.start() - 60)
    end = min(len(text), m.end() + radius)
    snippet = text[start:end].strip()
    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet = snippet + "..."
    return snippet


def _cache_is_fresh(source: str, max_age_hours: int = CACHE_TTL_HOURS) -> bool:
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT MAX(fetched_at) AS latest FROM regional_alerts WHERE source = ?",
            (source,),
        )
        row = cur.fetchone()
    finally:
        conn.close()

    if not row or not row["latest"]:
        return False
    try:
        ts = datetime.fromisoformat(row["latest"])
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - ts) < timedelta(hours=max_age_hours)
    except Exception:
        return False


def _save_alerts(source: str, rows: List[Dict[str, Any]]) -> None:
    now_str = _now_iso()
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM regional_alerts WHERE source = ?", (source,))
        if rows:
            cur.executemany(
                """
                INSERT OR REPLACE INTO regional_alerts (
                    source, pest_id, status, title, snippet, url,
                    observed_date, metric_value, metric_baseline, fetched_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        source,
                        r["pest_id"],
                        r.get("status", "INFO"),
                        r.get("title", ""),
                        r.get("snippet", ""),
                        r.get("url", ""),
                        r.get("observed_date", ""),
                        r.get("metric_value"),
                        r.get("metric_baseline"),
                        now_str,
                    )
                    for r in rows
                ],
            )
        else:
            # Store sentinel row so we respect TTL even when no alerts matched
            cur.execute(
                """
                INSERT OR REPLACE INTO regional_alerts (
                    source, pest_id, status, title, snippet, url, observed_date, fetched_at
                )
                VALUES (?, '_meta', 'OK', 'Checked — no active pest matches', '', '', '', ?)
                """,
                (source, now_str),
            )
        conn.commit()
    finally:
        conn.close()


def refresh_umass_landscape_message(force: bool = False) -> List[Dict[str, Any]]:
    """Fetches the latest UMass Extension Landscape Message and maps scouting notes to pest IDs."""
    source = "umass_landscape"
    if not force and _cache_is_fresh(source):
        return _load_cached_alerts(source)

    alerts: List[Dict[str, Any]] = []
    try:
        idx_resp = requests.get(UMASS_INDEX_URL, headers=HEADERS, timeout=15)
        idx_resp.raise_for_status()
        # Find dated message links like /agriculture-food-environment/landscape/landscape-message-november-13-2026
        matches = re.findall(
            r'href="([^"]*landscape-message-[a-z]+-\d{1,2}-\d{4}[^"]*)"',
            idx_resp.text,
            flags=re.I,
        )
        if not matches:
            _save_alerts(source, [])
            return []

        rel_url = matches[0]
        msg_url = rel_url if rel_url.startswith("http") else f"https://www.umass.edu{rel_url}"
        date_match = re.search(r"landscape-message-([a-z]+-\d{1,2}-\d{4})", msg_url, re.I)
        issue_label = date_match.group(1).replace("-", " ").title() if date_match else "Latest Issue"

        msg_resp = requests.get(msg_url, headers=HEADERS, timeout=20)
        msg_resp.raise_for_status()
        plain = _strip_html(msg_resp.text)

        for pest_id, patterns in UMASS_PEST_KEYWORDS.items():
            for pat in patterns:
                snippet = _extract_snippet(plain, pat)
                if snippet:
                    # Detect escalated outbreak/active language
                    is_high = bool(
                        re.search(
                            r"\b(outbreak|heavy|severe|active|hatch|crawler|epidemic|widespread|surge)\b",
                            snippet,
                            re.I,
                        )
                    )
                    alerts.append(
                        {
                            "pest_id": pest_id,
                            "status": "CONFIRMED_ACTIVE" if is_high else "MENTIONED",
                            "title": f"UMass Landscape Message ({issue_label})",
                            "snippet": snippet,
                            "url": msg_url,
                            "observed_date": issue_label,
                        }
                    )
                    break

        _save_alerts(source, alerts)
    except Exception as e:
        logger.warning("UMass Landscape Message refresh failed: %s", e)
        return _load_cached_alerts(source)

    return alerts


def refresh_caes_mosquito_monitor(force: bool = False) -> List[Dict[str, Any]]:
    """Checks CT CAES Mosquito Trapping & Arbovirus Surveillance portal for latest weekly summary."""
    source = "caes_mosquito"
    if not force and _cache_is_fresh(source):
        return _load_cached_alerts(source)

    alerts: List[Dict[str, Any]] = []
    try:
        resp = requests.get(CAES_MOSQUITO_URL, headers=HEADERS, timeout=15)
        resp.raise_for_status()

        # Find latest "Summary of Testing Results YYYY" PDF link
        pdf_matches = re.findall(
            r'href="([^"]*testing-summary[^"]*\.pdf[^"]*)"[^>]*>([^<]{5,120})<',
            resp.text,
            flags=re.I,
        )
        if pdf_matches:
            pdf_url, label = pdf_matches[0]
            pdf_url = html_lib.unescape(pdf_url)
            if not pdf_url.startswith("http"):
                pdf_url = f"https://portal.ct.gov{pdf_url}"
            date_m = re.search(r"as-of-([a-z]+-\d{1,2})", pdf_url, re.I)
            as_of = date_m.group(1).replace("-", " ").title() if date_m else label.strip()
            alerts.append(
                {
                    "pest_id": "mosquito",
                    "status": "MONITORED",
                    "title": f"CT CAES Mosquito Surveillance ({label.strip()})",
                    "snippet": f"Latest statewide CT trap & WNV/EEE report available (as of {as_of}).",
                    "url": pdf_url,
                    "observed_date": as_of,
                }
            )
        _save_alerts(source, alerts)
    except Exception as e:
        logger.warning("CT CAES mosquito monitor refresh failed: %s", e)
        return _load_cached_alerts(source)

    return alerts


def refresh_inaturalist_ct_velocity(
    force: bool = False, ref_year: Optional[int] = None
) -> List[Dict[str, Any]]:
    """
    Compares CT iNaturalist observation counts in `ref_year` (or latest completed/active year)
    against the prior 3-year CT baseline to flag regional population surges or crashes.
    """
    source = "inaturalist_ct"
    if not force and _cache_is_fresh(source):
        return _load_cached_alerts(source)

    now = datetime.now()
    # Early in the year (Jan-Apr), compare the prior full season; May-Dec compare current YTD vs prior 3yr same-date YTD
    if ref_year is not None:
        yr = ref_year
        same_mmdd = "12-31"
    elif now.month <= 4:
        yr = now.year - 1
        same_mmdd = "12-31"
    else:
        yr = now.year
        same_mmdd = now.strftime("%m-%d")

    alerts: List[Dict[str, Any]] = []
    try:
        for pest_id, taxon in INAT_TAXA.items():
            counts = {}
            for y in (yr - 3, yr - 2, yr - 1, yr):
                r = requests.get(
                    INAT_API_URL,
                    params={
                        "taxon_name": taxon,
                        "place_id": CT_PLACE_ID,
                        "d1": f"{y}-01-01",
                        "d2": f"{y}-{same_mmdd}",
                        "per_page": 0,
                    },
                    headers=HEADERS,
                    timeout=12,
                )
                if r.status_code == 200:
                    counts[y] = int(r.json().get("total_results", 0))

            if yr not in counts:
                continue
            cur_cnt = counts[yr]
            base_vals = [counts[y] for y in (yr - 3, yr - 2, yr - 1) if y in counts]
            baseline = sum(base_vals) / len(base_vals) if base_vals else 0.0

            if baseline >= 10:
                ratio = cur_cnt / baseline
                if ratio >= 1.5:
                    status = "SURGE"
                    desc = f"CT iNaturalist SURGE: {cur_cnt} sightings in {yr} ({ratio:.1f}× 3-yr CT avg of {baseline:.0f})"
                elif ratio <= 0.55:
                    status = "LOW_POPULATION"
                    desc = f"CT iNaturalist Low: {cur_cnt} sightings in {yr} ({ratio:.1f}× 3-yr CT avg of {baseline:.0f})"
                else:
                    status = "BASELINE"
                    desc = f"CT iNaturalist Normal: {cur_cnt} sightings in {yr} (3-yr CT avg {baseline:.0f})"
            else:
                status = "MONITORED"
                desc = f"CT iNaturalist: {cur_cnt} recorded CT sightings in {yr} (3-yr avg {baseline:.0f})"

            alerts.append(
                {
                    "pest_id": pest_id,
                    "status": status,
                    "title": f"iNaturalist CT ({taxon}, {yr})",
                    "snippet": desc,
                    "url": f"https://www.inaturalist.org/observations?place_id={CT_PLACE_ID}&taxon_name={taxon.replace(' ', '+')}",
                    "observed_date": f"{yr}-{same_mmdd}",
                    "metric_value": float(cur_cnt),
                    "metric_baseline": round(baseline, 1),
                }
            )
        _save_alerts(source, alerts)
    except Exception as e:
        logger.warning("iNaturalist CT velocity refresh failed: %s", e)
        return _load_cached_alerts(source)

    return alerts


def _load_cached_alerts(source: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db()
    try:
        cur = conn.cursor()
        if source:
            cur.execute(
                "SELECT * FROM regional_alerts WHERE source = ? AND pest_id != '_meta'",
                (source,),
            )
        else:
            cur.execute("SELECT * FROM regional_alerts WHERE pest_id != '_meta'")
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def get_regional_pest_context(
    lat: float,
    lon: float,
    station_id: Optional[str],
    target_date: Optional[str] = None,
    include_live_feeds: bool = True,
    force_refresh: bool = False,
) -> Dict[str, Dict[str, Any]]:
    """
    Combines multi-year local biocontrol/winter carryover with cached live regional
    feeds (UMass Landscape Message, CT CAES Mosquito, iNaturalist CT) into a unified
    per-pest `regional_context` dict.
    Note: For historical backtesting (target_date in a past year), live feeds are skipped
    so historical runs stay temporally pure and reflect only that year's multi-year climate carryover.
    """
    today_year = datetime.now().year
    is_historical_year = bool(target_date and int(target_date[:4]) < today_year)

    by_pest: Dict[str, Dict[str, Any]] = {}

    # 1. Multi-year biocontrol & winter carryover (works for BOTH live & historical backtests!)
    carryover = get_all_biocontrol_carryover(lat, lon, station_id, target_date)
    for pid, info in carryover.items():
        by_pest.setdefault(pid, {"pressure": "NORMAL", "signals": []})
        by_pest[pid]["carryover"] = info
        if info["status"] in ("OUTBREAK_WATCH", "ELEVATED", "SUPPRESSED"):
            by_pest[pid]["pressure"] = info["status"]
        if info.get("summary"):
            by_pest[pid]["signals"].append(
                {
                    "source": "Multi-Year Climate/Biocontrol",
                    "status": info["status"],
                    "text": info["summary"],
                    "url": "",
                }
            )

    # 2. Live CT / Southern New England surveillance feeds (skipped for past-year backtests)
    if include_live_feeds and not is_historical_year:
        live_rows: List[Dict[str, Any]] = []
        live_rows.extend(refresh_umass_landscape_message(force=force_refresh))
        live_rows.extend(refresh_caes_mosquito_monitor(force=force_refresh))
        live_rows.extend(refresh_inaturalist_ct_velocity(force=force_refresh))

        severity_rank = {
            "OUTBREAK_WATCH": 5,
            "SURGE": 4,
            "CONFIRMED_ACTIVE": 3,
            "ELEVATED": 3,
            "MENTIONED": 2,
            "MONITORED": 1,
            "BASELINE": 1,
            "NORMAL": 1,
            "LOW_POPULATION": 0,
            "SUPPRESSED": 0,
        }

        for row in live_rows:
            pid = row["pest_id"]
            entry = by_pest.setdefault(pid, {"pressure": "NORMAL", "signals": []})
            st = row.get("status", "MONITORED")
            entry["signals"].append(
                {
                    "source": row.get("title") or row.get("source"),
                    "status": st,
                    "text": row.get("snippet", ""),
                    "url": row.get("url", ""),
                    "observed_date": row.get("observed_date", ""),
                }
            )
            # Only let live feeds override SUPPRESSED when they show genuine escalation;
            # never let neutral BASELINE/MONITORED erase a real biocontrol/cold-crash signal.
            cur_p = entry["pressure"]
            if cur_p == "SUPPRESSED":
                if st in ("OUTBREAK_WATCH", "SURGE", "CONFIRMED_ACTIVE", "ELEVATED"):
                    entry["pressure"] = st
            elif severity_rank.get(st, 1) > severity_rank.get(cur_p, 1):
                entry["pressure"] = st

    return by_pest
