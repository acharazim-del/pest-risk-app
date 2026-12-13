"""
Base-rate backtest for the multi-year root-stress model (src/root_stress.py).

Runs the PRODUCTION evaluate_compounding_root_stress() over 20 years of real NOAA GHCN-Daily
station weather (4 CT stations), every species in data/tree_traits.json, and 4 soil archetypes,
then records how often trees are scored as carrying chronic root debt.

Why: a stress model is only useful if it separates trees and years. If ~every tree in every
year is flagged, the score is describing the regional climate, not the tree.

Data: download station CSVs first (public, no key):
  mkdir -p $GHCN_DIR && for s in USW00014740 USW00014758 USW00094702 USW00054734; do
    curl -s -o $GHCN_DIR/$s.csv https://noaa-ghcn-pds.s3.amazonaws.com/csv/by_station/$s.csv; done
ET0 is Hargreaves (from Tmax/Tmin + latitude), a stand-in for Open-Meteo's FAO Penman-Monteith ET0.
Hargreaves can run high in humid climates; re-test with ET0 x0.8 before trusting small differences.

Usage: GHCN_DIR=/path OUT_DIR=/path python3 tools/backtest_root_stress_base_rate.py
"""
import csv, json, math, os, sys, statistics
from collections import defaultdict
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from src.root_stress import evaluate_compounding_root_stress  # noqa
from src.data_models import SoilData  # noqa

GH = os.environ.get("GHCN_DIR", "./ghcn")
OUT = os.environ.get("OUT_DIR", ".")
STATIONS = {"USW00014740": ("Hartford-Bradley", 41.94), "USW00014758": ("New Haven", 41.26),
            "USW00094702": ("Bridgeport", 41.16), "USW00054734": ("Danbury", 41.37)}


def load(sid, lat):
    raw = defaultdict(dict)
    with open(f"{GH}/{sid}.csv") as f:
        for r in csv.DictReader(f):
            if r["ELEMENT"] in ("PRCP", "TMAX", "TMIN") and r["DATE"] >= "19990101" and not r["Q_FLAG"]:
                raw[r["DATE"]][r["ELEMENT"]] = int(r["DATA_VALUE"]) / 10.0
    rows = []
    for d, v in sorted(raw.items()):
        if "TMAX" not in v or "TMIN" not in v:
            continue
        dt = date(int(d[:4]), int(d[4:6]), int(d[6:]))
        tx, tn = v["TMAX"], v["TMIN"]
        J = dt.timetuple().tm_yday
        phi = math.radians(lat)
        dr = 1 + 0.033 * math.cos(2 * math.pi * J / 365)
        de = 0.409 * math.sin(2 * math.pi * J / 365 - 1.39)
        ws = math.acos(-math.tan(phi) * math.tan(de))
        Ra = 24 * 60 / math.pi * 0.0820 * dr * (ws * math.sin(phi) * math.sin(de) + math.cos(phi) * math.cos(de) * math.sin(ws))
        et0_mm = max(0.0, 0.0023 * 0.408 * Ra * ((tx + tn) / 2 + 17.8) * math.sqrt(max(0.0, tx - tn)))
        rows.append({"date": dt.isoformat(), "precip": v.get("PRCP", 0.0) / 25.4, "et0": et0_mm / 25.4,
                     "tmax": tx * 9 / 5 + 32, "tmin": tn * 9 / 5 + 32})
    return rows


SOILS = {
    "sandy_outwash": SoilData("x", "", "", sand_pct=80, aws_0_100=6.5, drainage_class="Excessively drained"),
    "wd_loam": SoilData("x", "", "", sand_pct=45, aws_0_100=15.0, drainage_class="Well drained"),
    "mwd_till": SoilData("x", "", "", sand_pct=50, aws_0_100=11.0, drainage_class="Moderately well drained", restrictive_depth_cm=55),
    "poorly": SoilData("x", "", "", sand_pct=35, aws_0_100=16.0, drainage_class="Poorly drained"),
}
traits = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "tree_traits.json")))

if __name__ == "__main__":
    out = []
    climo = defaultdict(list)
    for sid, (name, lat) in STATIONS.items():
        rows = load(sid, lat)
        # monthly climatology of P-ET0
        mon = defaultdict(lambda: [0.0, 0.0, 0])
        for r in rows:
            k = r["date"][:7]
            mon[k][0] += r["precip"]; mon[k][1] += r["et0"]; mon[k][2] += 1
        for k, (p, e, n) in mon.items():
            if n >= 25:
                climo[(name, int(k[5:]))].append((int(k[:4]), p, e, p - e))
        for yr in range(2006, 2026):
            for md in ("07-15", "09-15"):
                end = f"{yr}-{md}"
                start = f"{yr-5}-01-01"
                window = [r for r in rows if start <= r["date"] <= end]
                if len(window) < 1500:
                    continue
                for soil_name, soil in SOILS.items():
                    for t in traits:
                        res = evaluate_compounding_root_stress(window, soil, drought_tol=t["drought_tol"],
                                                               waterlogging_tol=t["waterlogging_tol"], habit=t["habit"], dbh_inches=18)
                        nd = sum(e["months"] for e in res["multi_year_events"] if e["type"] == "Drought")
                        ns = sum(e["months"] for e in res["multi_year_events"] if e["type"] == "Saturation")
                        out.append({"station": name, "end": end, "soil": soil_name, "species": t["common_name"],
                                    "dtol": t["drought_tol"], "wtol": t["waterlogging_tol"],
                                    "reserve": res["root_reserve_pct"], "debt": res["chronic_root_debt_score"],
                                    "drought_months": nd, "sat_months": ns, "n_episodes": len(res["multi_year_events"])})
    json.dump(out, open(os.path.join(OUT, "results.json"), "w"))
    json.dump({f"{k[0]}|{k[1]}": v for k, v in climo.items()}, open(os.path.join(OUT, "climo.json"), "w"))
    print(len(out))
