# Drought / Root-Stress Scoring Review — Findings & Redesign Plan

*Status: research and planning only. No production code changed. Date: 2026-12-13.*

## 1. The question

The multi-year compounding root-stress model (`src/root_stress.py`) seemed to flag nearly every
tree as already carrying root stress. Is that true of Connecticut trees, or a flaw in the model? And can the
output tell you what to do about a particular tree, rather than describing the whole region?

## 2. Short answer

**It is the model, not the trees.** Run against 20 years of real Connecticut weather, the
model rates **every tree, in every year, on every soil, for every species** as having chronic
root debt high enough to trigger the pest-risk multiplier. That includes years with
no drought at all. The cause is mechanical: the drought thresholds are fixed numbers that
an *ordinary* Connecticut June or July crosses about half the time, and the recovery rate is
slower than the damage rate. So the model settles at "about half of fine roots lost" in a normal climate.

The research does support the underlying idea: past droughts leave lasting effects. But
those effects come from *anomalous* (unusually severe) droughts, last **1–4 years**, and then fade. They
do not come from ordinary summer dryness, and they do not stack up indefinitely.

## 3. What the test showed

**Method.** I ran the production function `evaluate_compounding_root_stress()`, unmodified, on:
- Real daily weather from NOAA GHCN for 4 CT stations (Hartford-Bradley, New Haven, Bridgeport, Danbury), 1999–2025.
- Assessment dates of Jul 15 and Sep 15 for each year 2006–2025, each using a 5-year lookback.
- All 48 species in `tree_traits.json`.
- 4 soil archetypes: sandy outwash (AWS 6.5 cm, excessively drained), well-drained loam (15 cm), moderately-well-drained till with a restrictive layer, and poorly drained.
- 30,720 runs in total. The script is `tools/backtest_root_stress_base_rate.py`.

| Result | Value |
|---|---|
| Runs with chronic debt ≥ 2 (shown as a risk factor) | **100%** |
| Runs with chronic debt ≥ 4 (triggers the ×1.15–1.25 pest multiplier) | **100%** |
| Runs with chronic debt ≥ 6 | 97% |
| Median root reserve | 37% (10th–90th percentile: 20%–52%) |
| "Drought" months detected per 5 years | median 15, **identical on every soil type** |
| "Saturation" months detected per 5 years | median 4.5, **identical on every soil type, including excessively drained sand** |
| Median debt by assessment year | ranges 7.3–10.0. 2016 and 2022 (real droughts) score 9.1; 2007 scores highest (10.0) |
| Most drought-tolerant species (tol 4–5) on good loam | still 99% at debt ≥ 4 |

**Why it happens:**

1. **The thresholds sit inside normal weather.** Monthly P − ET₀ (rain minus evaporative demand) across these stations, 1999–2025:

   | Month | Median P−ET₀ | % of months ≤ −2.0″ ("Moderate drought") | % ≤ −3.0″ ("Severe") |
   |---|---|---|---|
   | May | −1.4″ | 38% | 14% |
   | June | −2.1″ | 52% | 38% |
   | July | −2.1″ | 53% | 37% |
   | August | −1.9″ | 45% | 19% |

   A Connecticut summer *normally* runs a monthly deficit. Trees cover it from water stored in the soil
   (a well-drained loam holds roughly 6″ in the top metre). The model counts that normal seasonal drawdown as root damage.
   The 2-month rolling test (≤ −3.4″ or ≤ −5.2″) catches even more ordinary months.

2. **Soil and species change how big the damage is, not whether it happens.** Whether an event is detected depends only on regional
   weather, so every tree near a given weather station gets the same list of events. Soil, species, size, and
   topography only scale the damage. That is why the output reads as a description of regional climate.

3. **Damage outpaces recovery, so the score has a built-in resting level.** Each event removes 4–8% of the remaining reserve, and the loss grows as reserve falls. Recovery
   restores only 6.5% of the *missing* reserve per benign month, ×0.78 for trees with DBH ≥ 24″. With about 3 "drought"
   months and about 4 benign months per season, the arithmetic settles at roughly 50% reserve in an average climate. The test
   produced 37% once soil and species multipliers are included.

4. **The chronic score sets a minimum on the displayed stress.** `effective_root_stress` is never lower than
   `chronic_debt × 0.85`. At a typical debt of 8.4, every tree displays a root stress of at least 7.1/10
   **year-round, including deciduous trees in January**.

**Is this an artifact of my test setup?** ET₀ here comes from Hargreaves (temperature-based), because Open-Meteo is blocked from
this sandbox. Hargreaves tends to read high in humid climates, so I re-ran with ET₀ cut 20%. **91% of runs
were still at debt ≥ 4.** The production setup also uses ERA5 root-zone soil moisture, which adds *more*
"Severe" triggers: its 15th-percentile cutoff is fitted to each site, so about 15% of growing-season months fall below it by construction.
So the real app probably flags at least as often as this test shows.

## 4. What the research says

| Question | Evidence | What it means for the model |
|---|---|---|
| Do droughts leave lasting effects? | Yes. Anderegg et al. 2015 (*Science*, 1,338 sites): growth stays reduced for **1–4 years** after *severe* drought. | A legacy flag is legitimate. It should be **time-limited** and triggered by **severe** events only. |
| What makes the legacy larger in the eastern US? | Kannenberg et al. 2019 (143 eastern-US tree-ring records): larger in **diffuse-porous** species (maples, birch, beech, tulip poplar), at **deep water-table** sites, and after **late-season (Aug–Sep)** droughts. | These are the tree-specific modifiers worth keeping. Timing matters more than raw monthly totals. |
| Do repeated droughts compound? | Often, but it depends on the type of tree. Anderegg et al. 2020 (*Nature Climate Change*): later droughts usually do more harm, especially in **conifers**. Broadleaf trees are more flexible and recover faster. Some studies also find "stress memory", where earlier drought helps trees cope with later drought. | Compounding should be modest, mostly for conifers, and only when two qualifying events fall inside the legacy window. It should not be compounding by default. |
| Do fine roots take years to recover? | No. Fine roots regrow within **weeks to months** after rewetting (e.g. spruce produced 7× control fine-root mass within 4 weeks of drought release). The slow parts of recovery are **stored carbohydrates**, **damaged water-conducting wood**, and **crown dieback**. | "Fine-root reserve" is the wrong thing to track. The lasting legacy is in carbon reserves and wood damage. Label it that way and let it fade over 1–4 seasons, not 5+ years. |
| How should drought be defined? | Relative to local climatology. The US Drought Monitor uses percentiles: D1 Moderate ≈ 20th, D2 Severe ≈ 10th, D3 Extreme ≈ 5th, D4 ≈ 2nd. Vicente-Serrano et al. 2013 (PNAS): tree response depends on SPEI drought indices at multi-month timescales, and humid biomes respond at longer ones. | Replace the fixed-inch thresholds with **percentiles of a 2–3-month water balance compared with the site's own 30-year record**. |
| When is a tree actually short of water? | FAO-56 (the standard irrigation reference): stress begins once the readily available water, roughly the first half of the soil's available water, is used up. | A daily soil-water budget per tree tells you **whether the tree needs water now and how much**. This is the most actionable output possible. |
| What actually killed CT trees recently? | The 2016–18 eastern-CT oak die-off. Ward et al. 2022 found **defoliation** drove mortality: 36% in severely defoliated stands, 7% moderate, about 1% low or none. A 2020 CAES workshop found no detectable *direct* drought effect on mortality. | Drought is a **contributing** factor. In this region it matters most when **combined with defoliation**. Defoliation is missing from the model. |
| Waterlogging | Kozlowski 1997: damage depends on species, **timing (growing season ≫ dormant)**, duration, and site. I found no clean day-count threshold. | Detect saturation only where soil and terrain allow water to stand (poor drainage, restrictive layer, low ground). Don't detect it from rainfall alone. |

## 5. What "actionable" should look like

The current model mixes three different things into one number. They should be split into **three separate outputs, each with a different
action**:

| Output | Changes over time? | What it tells you to do | Example output |
|---|---|---|---|
| **A. Site vulnerability** (static) | No: it is a property of soil, species, size, terrain and disturbance | Monitoring priority; mulch and soil-improvement planning | "High: sugar maple (drought-sensitive, diffuse-porous) on Hinckley sand, ridge position" |
| **B. Current water status** (now + 7-day outlook) | Daily | **Irrigate / don't irrigate, and how many inches** | "Soil water at 35% of capacity; stress since Aug 3. Apply ~1.2″ to refill the root zone. Without rain, critical by Aug 20." |
| **C. Drought legacy** (episodic) | Only after unusual events; fades over 1–4 seasons | **Scouting window** for drought-linked pests and diseases; no pruning or root disturbance during recovery | "2025 late-season drought (8th percentile at this site). Watch for borer and canker activity through 2027. Legacy fading: 2nd of 3 seasons." |

The current "root reserve 37%" becomes Output C. Most trees, most years, would show **no legacy**.
That empty result is what makes the flag meaningful when it does appear.

**Prototype check.** I ran a simple soil-water budget (FAO-56 style) on the same station data and ranked years by
growing-season stress days. The worst years it picked were 2016, 2010, 2020, 2015, 2022, 2024 and 2007, which are the actual CT
drought years. In other words, a model built this way separates the real droughts from ordinary seasons. One caution:
even the budget model shows ordinary summers with 70–100 days below 50% of soil water. Output C must therefore still use
**percentile triggers compared with local climatology**. A fixed "50% depleted" rule would repeat the current
problem. Output B can use the absolute depletion level, because "this tree is dry today, water it"
is correct even in a normal summer.

## 6. Proposed build plan (decomposed per build-methodology)

Each piece stands on its own and can ship by itself. Piece 1 comes first because it is the measuring tool every other piece is checked against.

### Piece 1 — Base-rate acceptance test (verification first)
**Stakes:** Medium. Without it, the next scoring change can't be checked any better than the last one.
**Bolts onto:** `tools/backtest_root_stress_base_rate.py` (already committed with this review)
**What is being built:** A pass/fail script that runs the root-stress model over 20 CT years and reports the share of trees flagged by year, soil and species, and checks that results match known drought years.
**New concepts:** base rate (how often something is flagged when nothing special is happening); backtest.
**Done looks like:** The script prints a pass/fail table. Pass criteria to agree on with you: in non-drought years, legacy flags appear on ≤ 15–20% of trees; in 2016, 2020, 2022 and 2024, sensitive species on droughty soils are flagged; sandy soils are flagged more often than loams.
**Desktop required:** No.
**Could go wrong:** NOAA S3 is unavailable (Phase 1: fall back to a cached CSV). Hargreaves differs from Open-Meteo ET₀ (Phase 2: once the host is allowed, run the same test on Open-Meteo data).
**Shape:** Phase 1: under 1 session. Phase 2: short.

### Piece 2 — Anomaly-based event detection (the core fix)
**Stakes:** High for credibility. This is the change that stops every tree from being flagged.
**Bolts onto:** `src/root_stress.py` and `src/weather_service.py`
**What is being built:** Replace the fixed-inch thresholds with percentiles of 2- and 3-month P−ET₀, compared against a 30-year climatology for the tree's weather grid cell. Use Open-Meteo's archive, which covers ERA5 back to 1940; fetch once per cell and cache. Event tiers follow the US Drought Monitor: ≤10th percentile = Severe, ≤5th = Extreme. Extra weight goes to August–September events.
**New concepts:** climatology and percentiles; caching a one-time download.
**Done looks like:** Piece 1 test passes. The detected event list differs by year and matches the known CT droughts.
**Could go wrong:** The 30-year fetch is large or slow (cache per grid cell; Phase 1). A cell is missing history (fall back to the nearest cached cell; Phase 2). The first assessment for a new area is slow (Phase 2).
**Shape:** Phase 1: 1–2 sessions. Phase 2: 1 session.

### Piece 3 — Replace "root reserve debt" with a time-limited legacy flag
**Bolts onto:** `src/root_stress.py` and `risk_engine.py`, where the chronic score is combined
**What is being built:** Each qualifying event creates a legacy that fades to zero over 2 growing seasons for broadleaf species and 3–4 for conifers, lengthened for diffuse-porous species and late-season events. Two qualifying events inside the window compound, more strongly for conifers. Remove the `chronic_debt × 0.85` minimum and the year-round display of stress. Output a plain-language scouting window instead of "reserve %".
**New concepts:** decay function, meaning a flag that fades over time.
**Done looks like:** In Piece 1, a 2022-drought tree shows a legacy in 2023–24 and none in 2026; most trees in most years show no legacy.
**Shape:** Phase 1: 1 session. Phase 2: 1 session.
*Depends on Piece 2's event list. It can be built against the current event list, but it will only show its value once Piece 2 is in.*

### Piece 4 — Daily soil-water budget, the "water now" output
**Stakes:** Highest client-facing value. It turns the tool into an irrigation decision aid.
**Bolts onto:** `weather_service.py` (daily precipitation, ET₀ and 7-day forecast are already fetched) plus the SSURGO AWS already pulled
**What is being built:** A per-tree daily water budget. Capacity comes from AWS scaled to rooting depth; demand comes from ET₀ × the site multiplier × a tree coefficient. Output is the current % of available water, the date stress began, inches needed to refill, and a projection of when the tree reaches critical without rain.
**New concepts:** water-balance "bucket" model; FAO-56 depletion.
**Done looks like:** For a test tree in Aug 2022, it reports stress and a refill amount. For Aug 2023, a wet summer, it reports OK.
**Could go wrong:** SSURGO AWS describes the soil, not the root zone (urban fill and compaction). Expose a manual override (Phase 1). Irrigated trees will read falsely dry. Add an "irrigated" input (Phase 1).
**Shape:** Phase 1: 1–2 sessions. Phase 2: 1 session plus one live-season check.

### Piece 5 — Saturation gated by soil
**What is being built:** Detect saturation only where drainage class, a restrictive layer, or low-lying terrain allows water to stand. Detection uses wet-percentile anomalies in the growing season. Small change; 1 session.

### Piece 6 (optional) — Defoliation as an input
**What is being built:** A manual or regional spongy-moth defoliation input (none / moderate / severe), the factor CT evidence links most strongly to mortality. It combines with the drought legacy. This would plug into the CT regional alert monitoring that already exists.

**Recommended order:** 1 → 2 → 3 gives the smallest change that fixes "everything is flagged". 4 is the biggest gain in actionability and can be built in parallel with 2 and 3. 5 and 6 are small follow-ons.

## 7. Open decisions for the owner

1. **Target base rate.** What share of trees should carry a legacy flag in an average year? My recommendation is about 10–20%, matching the top decile of local dryness plus sensitive sites.
2. **Network access.** Open-Meteo (`archive-api.open-meteo.com`) is blocked in this cloud sandbox. It is needed to run the Piece 1 and 2 tests on the same data the app uses. The alternative is NOAA station data only.
3. **Irrigation output.** Should Piece 4 report inches to apply, or gallons for the tree's root zone (gallons ≈ inches × 0.623 × area in ft²)?

## 8. Caveats on this review

- ET₀ in the test is Hargreaves, not Open-Meteo Penman-Monteith. The direction of the finding held even with a 20% cut.
- Station precipitation is a single point; the app uses ERA5 grid cells, which are smoother and may produce slightly fewer extremes.
- The research findings come mostly from forest tree-ring studies. Urban and landscape trees face extra stresses (compaction, heat, restricted rooting volume), and I found no urban-specific legacy durations.
- The Anderegg 2020 effect sizes come from secondary summaries; I did not read the full paper.

## Sources

- Anderegg et al. 2015, *Science* 349:528 — [Pervasive drought legacies in forest ecosystems](https://research.fs.usda.gov/treesearch/48848)
- Kannenberg et al. 2019, *Ecology Letters* 22:119 — [Drought legacies dependent on water table depth, wood anatomy and drought timing across the eastern US](https://harvardforest1.fas.harvard.edu/publications/pdfs/Kannenberg_EcoLetters_2019.pdf)
- Kannenberg, Schwalm & Anderegg 2020, *Ecology Letters* 23:891 — [Ghosts of the past](https://experts.nau.edu/en/publications/ghosts-of-the-past-how-drought-legacy-effects-shape-forest-functi/)
- Anderegg et al. 2020, *Nature Climate Change* 10:1091 — [Divergent forest sensitivity to repeated extreme droughts](https://www.nature.com/articles/s41558-020-00919-1)
- Vicente-Serrano et al. 2013, *PNAS* 110:52 — [Response of vegetation to drought time-scales](https://pmc.ncbi.nlm.nih.gov/articles/PMC3538253)
- Fine-root recovery after drought release (beech/spruce, Kranzberg) — [Frontiers in Forests & Global Change 2023](https://www.frontiersin.org/journals/forests-and-global-change/articles/10.3389/ffgc.2023.1197791/full)
- Drought stress memory — [PMC review](https://pmc.ncbi.nlm.nih.gov/articles/PMC8466371)
- US Drought Monitor classification — [droughtmonitor.unl.edu](https://droughtmonitor.unl.edu/About/AbouttheData/DroughtClassification.aspx), [NCEI](https://www.ncei.noaa.gov/node/9066)
- FAO-56 soil water availability — [fao.org](https://www.fao.org/3/x0490e/x0490e0e.htm)
- Kozlowski 1997, *Tree Physiology* monograph 1 — [Responses of woody plants to flooding and salinity](https://bibbase.org/network/publication/kozlowski-responsesofwoodyplantstofloodingandsalinity-1997)
- Oak decline, two-lined chestnut borer, Armillaria — [Minnesota DNR](https://www.dnr.state.mn.us/treecare/forest_health/oak_decline/index.html), [Missouri Extension](https://extension.missouri.edu/publications/v6/4)
- CT oak mortality 2016–18 — [UConn CLEAR](https://clear.uconn.edu/2019/05/29/oak-mortality-in-eastern-connecticut), [UConn Forestry "The Slow Storm"](https://ctforestry.cahnr.uconn.edu/?p=1836), [Ward et al. 2022](https://www.uvm.edu/femc/CI4/attachments/project/1875/Ward%20et%20al%20%282022%29%20gypsy%20moth.pdf)
- Weather data: [NOAA GHCN-Daily on AWS Open Data](https://noaa-ghcn-pds.s3.amazonaws.com/index.html)
