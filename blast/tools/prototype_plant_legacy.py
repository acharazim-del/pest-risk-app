"""
PROTOTYPE (research only, not wired into the app): plant-specific drought legacy flag.

Question it answers: can a legacy flag (a) hit ~10-20% of plant-seasons overall, and (b) flag
arborvitae and rhododendron for the fall-2024 drought (owner's field observation: widespread
dieback) without flagging every tree?

Method, per plant, per season:
  1. Site climate anomaly: rolling 60-day P-ET0, as a percentile of the same calendar window
     (+/-15 days) across 1991-2024 at this grid cell. Only days at or below the 20th percentile count.
  2. Plant root-zone water: daily FAO-56-style bucket. Capacity (TAW) = soil AWS x the plant's rooting depth.
  3. Severity, two variants:
       "depleted_days": dryness-weighted days with the root zone < 30% full   (v3)
       "unmet_inches" : inches of transpiration demand the plant could not meet (v4)
     Severity is summed only inside the plant's vulnerable window (evergreens Jul-Nov, deciduous Jun-Sep).
  4. Rarity tier: a season is flagged if its severity reaches the plant's 1-in-N-year level, set once on a
     reference loam (AWS 15 cm) and applied as an absolute cutoff on other soils.

Findings (2026-12-13, Hamden ERA5): v3 flags 2024 for arborvitae and rhododendron (ranked #1 of 34),
not for maple or oak; base rate 13-15%. v4 misses fall 2024 because Sep-Oct ET0 is small. The fall
mechanism is dry soil going into winter (winter desiccation), not summer-style transpiration shortfall,
so the build needs two pathways. In both variants soil type barely changes the flags; that is unresolved.

Usage: python3 tools/prototype_plant_legacy.py [path/to/openmeteo.json]
"""
import bisect, json, os, sys
from collections import defaultdict
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "fixtures", "openmeteo_era5_hamden_1991_2025.json")
d = json.load(open(path))["daily"]
days = [(date.fromisoformat(t), p or 0.0, e or 0.0)
        for t, p, e in zip(d["time"], d["precipitation_sum"], d["et0_fao_evapotranspiration"])]

wb, acc = [], 0.0                       # rolling 60-day P-ET0
for i, (t, p, e) in enumerate(days):
    acc += p - e
    if i >= 60:
        acc -= days[i - 60][1] - days[i - 60][2]
    wb.append(acc if i >= 59 else None)

by_doy = defaultdict(list)              # climatology by day of year, baseline <= 2024
for (t, _, _), w in zip(days, wb):
    if w is not None and t.year <= 2024:
        by_doy[t.timetuple().tm_yday].append(w)
clim = {doy: sorted(v for k in range(doy - 15, doy + 16) for v in by_doy.get((k - 1) % 366 + 1, []))
        for doy in range(1, 367)}
def pct(t, w):
    v = clim[t.timetuple().tm_yday]
    return 100 * bisect.bisect_right(v, w) / len(v)

PLANTS = {  # rooting depth cm, evergreen, vulnerable months, rarity tier (% of years)
    "Rhododendron": (30, True, range(7, 12), 20),
    "Arborvitae":   (45, True, range(7, 12), 20),
    "Sugar maple":  (90, False, range(6, 10), 10),
    "White oak":    (100, False, range(6, 10), 5),
}
SOILS = {"loam AWS15": 15.0, "mwd till AWS11": 11.0, "sandy AWS6.5": 6.5}
YEARS = range(1992, 2026)

def severity(aws_cm, depth, evg, win, variant):
    taw = aws_cm / 2.54 * min(depth, 100) / 100
    S, sev = taw, defaultdict(float)
    for (t, p, e), w in zip(days, wb):
        m = t.month
        grow = (4 <= m <= 11) if evg else (4 <= m <= 10)
        kc = 0.85 if grow else (0.35 if evg else 0.15)
        ks = 1.0 if S >= 0.5 * taw else S / (0.5 * taw)
        S = min(taw, max(0.0, S + p - kc * ks * e))
        if m in win and w is not None:
            pc = pct(t, w)
            if pc <= 20:
                if variant == "depleted_days" and S < 0.30 * taw:
                    sev[t.year] += (20 - pc) / 20
                elif variant == "unmet_inches":
                    sev[t.year] += kc * (1 - ks) * e
    return sev

for variant in ("depleted_days", "unmet_inches"):
    print(f"\n=== severity = {variant} ===")
    rates = defaultdict(list)
    for name, (depth, evg, win, tier) in PLANTS.items():
        ref = severity(15.0, depth, evg, win, variant)
        vals = sorted((ref[y] for y in YEARS), reverse=True)
        thr = max(vals[max(1, round(len(vals) * tier / 100)) - 1], 1e-9)
        for soil, aws in SOILS.items():
            sev = ref if aws == 15.0 else severity(aws, depth, evg, win, variant)
            fl = [y for y in YEARS if sev[y] >= thr]
            rates[soil].append(len(fl) / len(YEARS))
            print(f" {name:13} {soil:15} {len(fl):2}/{len(YEARS)}  2024:{'FLAG' if 2024 in fl else '-':5} {fl}")
    for s, v in rates.items():
        print(f" base rate {s}: {100 * sum(v) / len(v):.0f}%")
