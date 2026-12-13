"""
Drought-legacy acceptance test (Piece 1 of docs/drought_scoring_review.md).

Purpose: a fixed yardstick for any drought / root-stress scoring change. It runs a model over
20 Connecticut seasons on saved weather (no API quota), and checks the result against the
owner-approved targets and field observations in data/drought_field_cases.json:

  1. base_rate     10-20% of plant-seasons flagged (species x soil x year, open site)
  2. drought_years drought and post-drought years flagged >= 2x as often as quiet years
  3. soil_order    excessively drained sand flagged more often than well-drained loam
  4. field cases   e.g. arborvitae and rhododendron flagged for fall 2024; maple and oak not
  5. comparisons   e.g. woods-edge arborvitae scores worse than the same hedge in the open

A "plant-season" is assessed once per year at the end of the season (Nov 30, after the fall
dry-soil-into-winter window). "Flagged" means the model says a drought legacy is active then.

Models plug in as adapters: a callable (rows, assess_date, traits, soil, context, dbh) ->
Assessment(flag, score, note). Today there is one, "current": the production
evaluate_compounding_root_stress() fed exactly as risk_engine feeds it, flagged when chronic
root debt >= 4.0 (the level at which risk_engine applies the x1.15-1.25 pest multiplier).
Pieces 2-3 add their new model as another adapter and must make this test pass.

Usage (from blast/):
  python3 tools/drought_acceptance.py                       # current model, Hamden fixture
  python3 tools/drought_acceptance.py --json out.json       # also save full results
Exit code: 0 if every gating check passes, 1 otherwise.
"""
from __future__ import annotations

import argparse
import bisect
import json
import os
import sys
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

BLAST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, BLAST_DIR)
from src.data_models import ContextFactors, SoilData  # noqa: E402
from src.lidar_context import compute_site_light_and_competition_modifiers  # noqa: E402
from src.root_stress import evaluate_compounding_root_stress  # noqa: E402

CASES_PATH = os.path.join(BLAST_DIR, "data", "drought_field_cases.json")
TRAITS_PATH = os.path.join(BLAST_DIR, "data", "tree_traits.json")

ASSESS_MMDD = "11-30"          # end-of-season assessment date (fixture ends 2025-11-30)
DEFAULT_YEARS = range(2006, 2026)
DEFAULT_DBH = 12.0             # production default for evaluate_compounding_root_stress

# Soil archetypes, the same four used in the review's §3 backtest.
SOILS: Dict[str, SoilData] = {
    "sandy_outwash": SoilData("sandy outwash", "", "", sand_pct=80, aws_0_100=6.5,
                              drainage_class="Excessively drained"),
    "wd_loam": SoilData("well-drained loam", "", "", sand_pct=45, aws_0_100=15.0,
                        drainage_class="Well drained"),
    "mwd_till": SoilData("mod. well drained till", "", "", sand_pct=50, aws_0_100=11.0,
                         drainage_class="Moderately well drained", restrictive_depth_cm=55),
    "poorly": SoilData("poorly drained", "", "", sand_pct=35, aws_0_100=16.0,
                       drainage_class="Poorly drained"),
}


@dataclass
class Assessment:
    flag: bool                 # drought legacy active at the assessment date
    score: float               # higher = worse; used for comparison cases
    note: str = ""


Adapter = Callable[[List[dict], str, dict, SoilData, ContextFactors, float], Assessment]


# ---------------------------------------------------------------- data loading

def load_fixture(path: str) -> List[dict]:
    """Open-Meteo archive JSON -> daily rows in the format weather_service hands to the model."""
    d = json.load(open(path))["daily"]
    rows = []
    for i, t in enumerate(d["time"]):
        rows.append({
            "date": t,
            "tmax": d["temperature_2m_max"][i],
            "tmin": d["temperature_2m_min"][i],
            "precip": d["precipitation_sum"][i],
            "et0": d["et0_fao_evapotranspiration"][i],
            "soil_moisture_surface": d["soil_moisture_0_to_7cm_mean"][i],
            "soil_moisture_root": d["soil_moisture_28_to_100cm_mean"][i],
        })
    return rows


def load_config(path: str = CASES_PATH) -> dict:
    return json.load(open(path))


def load_traits(path: str = TRAITS_PATH) -> Dict[str, dict]:
    return {t["common_name"]: t for t in json.load(open(path))}


def context_for(site: str, config: dict) -> ContextFactors:
    spec = {k: v for k, v in config["site_contexts"][site].items() if not k.startswith("_")}
    return ContextFactors(**spec)


# ---------------------------------------------------------------- model adapters

def current_model(rows: List[dict], assess_date: str, traits: dict, soil: SoilData,
                  ctx: ContextFactors, dbh: float) -> Assessment:
    """Production root-stress model, fed the same 5-year window and site modifiers as risk_engine."""
    start = f"{int(assess_date[:4]) - 5}-01-01"   # weather_service.fetch_multiyear_climate(years=5)
    dates = [r["date"] for r in rows]
    window = rows[bisect.bisect_left(dates, start):bisect.bisect_right(dates, assess_date)]
    site = compute_site_light_and_competition_modifiers(ctx, shade_tol=float(traits.get("shade_tol", 3.0)))
    res = evaluate_compounding_root_stress(
        daily_climate=window,
        soil=soil,
        drought_tol=float(traits.get("drought_tol", 2.8)),
        waterlogging_tol=float(traits.get("waterlogging_tol", 1.8)),
        habit=traits.get("habit", "deciduous"),
        dbh_inches=dbh,
        rootzone_disturbance=ctx.rootzone_disturbance,
        et0_site_multiplier=float(site["et0_multiplier"]),
        light_recovery_factor=float(site["recovery_multiplier"]),
        topo_position=str(site["topo_position"]),
    )
    debt = res["chronic_root_debt_score"]
    return Assessment(flag=debt >= 4.0, score=debt,
                      note=f"chronic debt {debt:.1f}, reserve {res['root_reserve_pct']:.0f}%")


ADAPTERS: Dict[str, Adapter] = {"current": current_model}


# ---------------------------------------------------------------- running

def run(adapter: Adapter, rows: List[dict], config: dict, traits: Dict[str, dict],
        years=DEFAULT_YEARS, species: Optional[List[str]] = None, soils: Optional[List[str]] = None) -> dict:
    """Assess the base panel (open site) plus every field and comparison case."""
    species = species or list(traits)
    soils = soils or list(SOILS)
    cache: Dict[tuple, Assessment] = {}

    def assess(sp: str, soil: str, site: str, year: int) -> Assessment:
        key = (sp, soil, site, year)
        if key not in cache:
            cache[key] = adapter(rows, f"{year}-{ASSESS_MMDD}", traits[sp], SOILS[soil],
                                 context_for(site, config), DEFAULT_DBH)
        return cache[key]

    panel = [{"species": sp, "soil": so, "year": y, "flag": a.flag, "score": a.score}
             for sp in species for so in soils for y in years
             for a in [assess(sp, so, "open", y)]]
    cases = []
    for c in config.get("field_cases", []):
        a = assess(c["species"], c["soil"], c["site"], c["season_year"])
        cases.append({**c, "flag": a.flag, "score": a.score, "note": a.note})
    comps = []
    for c in config.get("comparison_cases", []):
        w = assess(c["species"], c["soil"], c["worse_site"], c["season_year"])
        b = assess(c["species"], c["soil"], c["better_site"], c["season_year"])
        comps.append({**c, "worse_score": w.score, "better_score": b.score,
                      "worse_flag": w.flag, "better_flag": b.flag, "worse_note": w.note, "better_note": b.note})
    return {"panel": panel, "field_cases": cases, "comparison_cases": comps, "years": list(years)}


# ---------------------------------------------------------------- checks

@dataclass
class Check:
    name: str
    passed: bool
    gating: bool
    measured: str
    target: str
    detail: str = ""
    passes_by_flagging: bool = False   # a model that flags more can pass this (see hollow_passes)


def _rate(items: List[dict]) -> Optional[float]:
    return sum(i["flag"] for i in items) / len(items) if items else None


def year_groups(years: List[int], location: dict):
    """Split years into drought-affected (drought year or the year after) and quiet (no drought in 3 years)."""
    dry = set(location["known_drought_years"])
    skip = set(location.get("ambiguous_years", []))
    affected = [y for y in years if (y in dry or y - 1 in dry) and y not in skip]
    quiet = [y for y in years if not ({y, y - 1, y - 2} & dry) and y not in skip]
    return affected, quiet


def evaluate(results: dict, config: dict, location: dict) -> List[Check]:
    t = config["targets"]
    panel = results["panel"]
    checks: List[Check] = []

    rate = _rate(panel)
    checks.append(Check("base_rate", t["base_rate_min"] <= rate <= t["base_rate_max"], True,
                        f"{rate:.0%}", f"{t['base_rate_min']:.0%}-{t['base_rate_max']:.0%}",
                        f"{sum(p['flag'] for p in panel)} of {len(panel)} plant-seasons flagged"))

    affected, quiet = year_groups(results["years"], location)
    ra = _rate([p for p in panel if p["year"] in affected])
    rq = _rate([p for p in panel if p["year"] in quiet])
    if ra is None or rq is None:
        checks.append(Check("drought_years", False, True, "n/a", "", "no affected or no quiet years in range"))
    else:
        ratio = float("inf") if rq == 0 and ra > 0 else (ra / rq if rq else 0.0)
        checks.append(Check("drought_years", ratio >= t["drought_year_ratio_min"], True,
                            f"{ra:.0%} vs {rq:.0%} (x{ratio:.2f})", f">= x{t['drought_year_ratio_min']:.1f}",
                            f"affected years {affected}; quiet years {quiet}"))

    rs = _rate([p for p in panel if p["soil"] == "sandy_outwash"])
    rl = _rate([p for p in panel if p["soil"] == "wd_loam"])
    if rs is not None and rl is not None:
        checks.append(Check("soil_order", rs > rl, True, f"sand {rs:.0%} vs loam {rl:.0%}", "sand > loam",
                            passes_by_flagging=True))

    for c in results["field_cases"]:
        want = c["expect"] == "flagged"
        checks.append(Check(c["id"], c["flag"] == want, c["gating"],
                            "flagged" if c["flag"] else "not flagged", c["expect"].replace("_", " "),
                            f"{c['note']}; evidence {c['confidence']}", passes_by_flagging=want))

    for c in results["comparison_cases"]:
        checks.append(Check(c["id"], c["worse_score"] > c["better_score"], c["gating"],
                            f"{c['worse_site']} {c['worse_score']:.1f} vs {c['better_site']} {c['better_score']:.1f}",
                            f"{c['worse_site']} worse", f"{c['worse_note']} vs {c['better_note']}",
                            passes_by_flagging=True))
    return checks


def hollow_passes(checks: List[Check], config: dict, results: dict) -> List[str]:
    """Checks that pass only because the model flags too much: while the base rate is above target,
    'X should be flagged / worse' passes say nothing about whether the model can tell trees apart."""
    if _rate(results["panel"]) <= config["targets"]["base_rate_max"]:
        return []
    return [c.name for c in checks if c.passed and c.passes_by_flagging]


# ---------------------------------------------------------------- report

def report(results: dict, checks: List[Check], location: dict, model: str, hollow=()) -> str:
    panel = results["panel"]
    affected, quiet = year_groups(results["years"], location)
    out = [f"Drought-legacy acceptance test — model '{model}', {location['county']}",
           f"{len(panel)} plant-seasons ({len({p['species'] for p in panel})} species x "
           f"{len({p['soil'] for p in panel})} soils x {len(results['years'])} years), assessed {ASSESS_MMDD} each year", ""]

    out.append("Flag rate by year   (D = drought/post-drought year, q = quiet year)")
    for y in results["years"]:
        r = _rate([p for p in panel if p["year"] == y])
        tag = "D" if y in affected else ("q" if y in quiet else " ")
        out.append(f"  {y} {tag} {r:5.0%} {'#' * round(r * 40)}")
    out.append("")
    out.append("Flag rate by soil")
    for s in SOILS:
        r = _rate([p for p in panel if p["soil"] == s])
        if r is not None:
            out.append(f"  {s:14} {r:5.0%}")
    out.append("")
    by_sp = sorted(((sp, _rate([p for p in panel if p["species"] == sp])) for sp in {p["species"] for p in panel}),
                   key=lambda x: (-x[1], x[0]))
    out.append("Flag rate by species (highest 5 / lowest 5)")
    for sp, r in by_sp[:5] + ([("...", None)] if len(by_sp) > 10 else []) + by_sp[-5:]:
        out.append(f"  {sp:24} {'' if r is None else f'{r:5.0%}'}")
    out.append("")
    out.append(f"{'Check':42} {'Result':6} {'Measured':36} Target")
    for c in checks:
        res = ("PASS" if c.passed else "FAIL") if c.gating else ("info" if c.passed else "info!")
        if c.name in hollow:
            res += "*"
        out.append(f"{c.name:42} {res:6} {c.measured:36} {c.target}")
    gating = [c for c in checks if c.gating]
    n_pass = sum(c.passed for c in gating)
    out.append("")
    if hollow:
        out.append("* passes only because the model flags almost everything (base rate above target);")
        out.append("  it shows nothing about whether the model separates trees, sites or years.")
    out.append(f"OVERALL: {'PASS' if n_pass == len(gating) else 'FAIL'} ({n_pass} of {len(gating)} gating checks pass)")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--model", default="current", choices=sorted(ADAPTERS))
    ap.add_argument("--location", default="hamden")
    ap.add_argument("--json", help="write full results and checks to this path")
    args = ap.parse_args(argv)

    config = load_config()
    location = config["locations"][args.location]
    rows = load_fixture(os.path.join(BLAST_DIR, location["fixture"]))
    traits = load_traits()
    results = run(ADAPTERS[args.model], rows, config, traits)
    checks = evaluate(results, config, location)
    hollow = hollow_passes(checks, config, results)
    print(report(results, checks, location, args.model, hollow))
    if args.json:
        json.dump({"model": args.model, "location": args.location, **results,
                   "checks": [c.__dict__ for c in checks], "hollow_passes": hollow}, open(args.json, "w"), indent=1)
    return 0 if all(c.passed for c in checks if c.gating) else 1


if __name__ == "__main__":
    sys.exit(main())
