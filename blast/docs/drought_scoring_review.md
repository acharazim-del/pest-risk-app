# Drought / Root-Stress Scoring Review — Findings & Redesign Plan

*Status: no production code changed. Date: 2026-12-13 (round 2 added the same day: §7 decisions, §8 findings). **Piece 1 Phase 1 built (§6, Piece 1 status); Pieces 2–6 not started.***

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
**Done looks like:** The script prints a pass/fail table. Pass criteria: overall legacy-flag rate 10–20% of plant-seasons (owner-approved); **arborvitae and rhododendron flagged for fall 2024** (owner field case); maple and oak *not* flagged for fall 2024; sandy soils flagged more often than loams; plus any further owner field records (§8.6).
**Desktop required:** No.
**Could go wrong:** Open-Meteo quota runs out mid-test (Phase 1: run from cached fixtures such as `tools/fixtures/`, and fetch new locations sparingly). One location isn't representative (Phase 2: add 3–4 more cached CT grid cells, coastal and northwest hills).
**Shape:** Phase 1: under 1 session. Phase 2: short.

**Status (2026-12-13): Phase 1 built.**
- Run from `blast/`: `python3 tools/drought_acceptance.py`. It takes about 30 s, uses the saved Hamden ERA5 file and costs no quota. Exit code 0 means every gating check passes.
- Targets, known drought years (with sources) and owner field cases live in `data/drought_field_cases.json`. Add a row per new field observation.
- Tests for the test itself: `python3 -m pytest tests -q`. They show that a model that flags everything fails, a model that flags nothing fails, and a model with the right behaviour passes. Three deliberate breaks of the script were each caught.
- A new model plugs in as an adapter (`ADAPTERS` in the script). Pieces 2–3 must make it pass.

**Baseline, current production model** (flagged = chronic debt ≥ 4, the pest-multiplier level; assessed Nov 30 each year, 2006–2025):

| Check | Result |
|---|---|
| Base rate 10–20% | **FAIL**: 3,827 of 3,840 plant-seasons flagged (99.7%) |
| Drought/post-drought years flagged ≥ 2× quiet years | **FAIL**: 100% vs 100% |
| Sand flagged more often than loam | passes, but only because nearly everything is flagged (100% vs 99%) |
| Arborvitae and rhododendron flagged for fall 2024 | pass, but only because nearly everything is flagged |
| Sugar maple and white oak *not* flagged for fall 2024 | **FAIL** (both flagged) |
| Woods-edge arborvitae worse than open-sun arborvitae, 2024 | part shade: passes (9.6 vs 9.3), but only because nearly everything is flagged. Deep shade: **FAIL** (9.0 vs 9.3) |
| Overall | **FAIL**, 4 of 9 gating checks, all 4 passes being of that kind |

The test marks a pass that a model can earn just by flagging more (soil order, "should be flagged", "should score worse") with `*` while the base rate is above target, so it can't be read as evidence.

**What the build found:**
- **Fall 2025 was also a drought year here.** The Governor declared a Stage 2 drought advisory for Fairfield, Middlesex and New Haven counties in October 2025. The known drought years for Hamden are now 2016, 2020, 2022, 2024 and 2025.
- **The woods-edge result depends on how the site is described.** Described as part shade under taller trees, the current model scores the woods-edge hedge worse, because being overtopped slows its recovery rate. That penalty applies every year, droughts or not, so it is not modelling water competition. Described as deep shade, the model's evapotranspiration reduction wins and the woods-edge hedge scores *better*. The test now requires "worse" under both descriptions.
- **The US Drought Monitor county-history lookup** (via Firecrawl's data library) returned no rows for New Haven County for any year from 2006 to 2025. The known drought years therefore come from Connecticut state documents (sources in the JSON), not from weekly USDM data.

**Open questions for the owner:**
1. *What exactly must be 10–20%?* The test measures plant-seasons with a legacy **active** at the end of the season. The §8.3 prototype measured seasons with a **new qualifying event** (13–15%). With legacies lasting 2–4 seasons, an event rate of 13–15% would give an active-legacy rate of roughly 25–45%, which would fail this test. One of the two definitions has to be chosen before Piece 3 is tuned.
2. *The 2× drought-year ratio* is a threshold I proposed so a model can't hit 10–20% by flagging random years. It needs owner approval or a different number.

**Phase 2 (not done):** add 3–4 more saved CT grid cells (coastal and northwest hills) with their own known drought years, and more owner field records (§8.6).

### Piece 2 — Anomaly-based event detection (the core fix)
**Stakes:** High for credibility. This is the change that stops every tree from being flagged.
**Bolts onto:** `src/root_stress.py` and `src/weather_service.py`
**What is being built:** Replace the fixed-inch thresholds with percentiles of 2- and 3-month P−ET₀, compared against a 30-year climatology for the tree's weather grid cell. Source: Open-Meteo archive cached once per grid cell (about 850 calls per cell; quota and licence in §8.4), or NOAA nClimGrid for climatology plus Open-Meteo for recent days only. Event tiers follow the US Drought Monitor: ≤10th percentile = Severe, ≤5th = Extreme. Extra weight goes to August–September events.
**New concepts:** climatology and percentiles; caching a one-time download.
**Done looks like:** Piece 1 test passes. The detected event list differs by year and matches the known CT droughts.
**Could go wrong:** The 30-year fetch is large or slow (cache per grid cell; Phase 1). A cell is missing history (fall back to the nearest cached cell; Phase 2). The first assessment for a new area is slow (Phase 2).
**Shape:** Phase 1: 1–2 sessions. Phase 2: 1 session.

### Piece 3 — Replace "root reserve debt" with a time-limited legacy flag
**Bolts onto:** `src/root_stress.py` and `risk_engine.py`, where the chronic score is combined
**What is being built:** Two pathways (§8.3): summer water shortfall (all species) and dry soil going into winter (evergreens). A plant-specific vulnerable season and rarity tier decide whether a season qualifies. Each qualifying event creates a legacy that fades to zero over 2 growing seasons for broadleaf species and 3–4 for conifers, lengthened for diffuse-porous species and late-season events. Two qualifying events inside the window compound, more strongly for conifers. Remove the `chronic_debt × 0.85` minimum and the year-round display of stress. Output a plain-language scouting window instead of "reserve %".
**New concepts:** decay function, meaning a flag that fades over time.
**Done looks like:** In Piece 1, a 2022-drought tree shows a legacy in 2023–24 and none in 2026; most trees in most years show no legacy.
**Shape:** Phase 1: 1 session. Phase 2: 1 session.
*Depends on Piece 2's event list. It can be built against the current event list, but it will only show its value once Piece 2 is in.*

### Piece 4 — Daily soil-water budget, the "water now" output
**Stakes:** Highest client-facing value. It turns the tool into an irrigation decision aid.
**Bolts onto:** `weather_service.py` (daily precipitation, ET₀ and 7-day forecast are already fetched) plus the SSURGO AWS already pulled
**What is being built:** A per-tree daily water budget. Capacity comes from AWS scaled to rooting depth; demand comes from ET₀ × the site multiplier × a tree coefficient. Output is the current % of available water, the date stress began, **gallons per watering** (§8.5: inches to refill × 0.623 × dripline ft², cross-checked against 5–15 gal per inch of trunk diameter), and a projection of when the plant reaches critical without rain. In the fall it gives a before-freeze watering instruction for evergreens.
**New concepts:** water-balance "bucket" model; FAO-56 depletion.
**Done looks like:** For a test tree in Aug 2022, it reports stress and a refill amount. For Aug 2023, a wet summer, it reports OK.
**Could go wrong:** SSURGO AWS describes the soil, not the root zone (urban fill and compaction). Expose a manual override (Phase 1). Irrigated trees will read falsely dry. Add an "irrigated" input (Phase 1).
**Shape:** Phase 1: 1–2 sessions. Phase 2: 1 session plus one live-season check.

### Piece 5 — Saturation gated by soil
**What is being built:** Detect saturation only where drainage class, a restrictive layer, or low-lying terrain allows water to stand. Detection uses wet-percentile anomalies in the growing season. Small change; 1 session.

### Piece 6 (optional) — Defoliation as an input
**What is being built:** A manual or regional spongy-moth defoliation input (none / moderate / severe), the factor CT evidence links most strongly to mortality. It combines with the drought legacy. This would plug into the CT regional alert monitoring that already exists.

**Recommended order:** 1 → 2 → 3 gives the smallest change that fixes "everything is flagged". 4 is the biggest gain in actionability and can be built in parallel with 2 and 3. 5 and 6 are small follow-ons.

## 7. Owner decisions (resolved 2026-12-13)

1. **Target base rate: 10–20%** of plant-seasons carry a legacy flag in an average year.
2. **Field calibration case (owner's observation):** after the **fall-2024 drought**, nearly every **arborvitae** and **rhododendron** showed significant dieback. The legacy flag must be active for those plants from fall 2024. This becomes a pass/fail check in Piece 1.
3. **Irrigation output: gallons per plant.**
4. **Open-Meteo: yes.** A dedicated cloud environment `pest-risk-app` was created, allowing `archive-api.open-meteo.com`, `api.open-meteo.com` and `sdmdataaccess.sc.egov.usda.gov`. Nothing has to run locally. See §8.4 for the quota and licence findings.

5. **Commercial use: no.** The app is for the owner's personal use for now, so the Open-Meteo free tier's non-commercial terms apply (CC BY 4.0 attribution still required). Revisit if it is ever used for paying clients.
6. **Project status: standby.** Phase 1 has not started; owner is holding.

## 8. Round 2 findings (2026-12-13, after owner decisions)

### 8.1 The main finding holds on the app's own data
I pulled 35 years of Open-Meteo ERA5 data (Hamden, 41.38 / −72.90; FAO-56 ET₀ plus root-zone soil moisture, the
inputs production uses) and re-ran the current model. Over 3,840 runs, **99% scored chronic debt ≥ 4** (median 7.9).
The Hargreaves caveat in §3 no longer matters.

### 8.2 Fall 2024 was extreme by any measure
| Source | Sep–Oct 2024 rank (driest = 1) |
|---|---|
| Hartford-Bradley station, 1949–2024 | **1 of 76** (1.17″ rain; median 7.59″) |
| Bridgeport station, 1948–2024 | **1 of 77** (0.84″) |
| New Haven station | 1 of 51 |
| Danbury station | 1 of 27 |
| Open-Meteo ERA5, Hamden, 1991–2024 | **1 of 34** (Aug–Oct and Sep–Nov also #1) |

Measured over Aug–Oct, the stations rank it only 7th–29th percentile. **Window length and timing decide whether this event is seen at all:**
it was a short, late, extreme drought.

### 8.3 Prototype: can a plant-specific legacy flag meet the targets?
Script: `tools/prototype_plant_legacy.py`, run on the saved ERA5 file in `tools/fixtures/` so it costs no quota.
Each plant gets a rooting depth (rhododendron about 30 cm, arborvitae about 45 cm; both shallow and fibrous per the American Rhododendron Society and the NDSU Tree Handbook),
a vulnerable season, and a rarity tier: 1-in-5-year for sensitive shallow evergreens, 1-in-10 for sugar maple, 1-in-20 for white oak.

| Version | What a "drought season" is | Fall 2024 → arborvitae / rhodo | Fall 2024 → maple / oak | Base rate |
|---|---|---|---|---|
| v1 | ≥ 14 days of (≤10th-pct dryness AND root zone < 30% full) | flagged | flagged | **33–38%, too high**; species barely differ |
| v2/v3 | dryness-weighted depleted days inside the plant's vulnerable window, scored against its rarity tier | **flagged: ranked #1 of 34** | **not flagged** | **13–15%, on target** |
| v4 | inches of unmet transpiration (physically "how thirsty") | **missed** | not flagged | 14–15% |

**What this shows:**
- **Fall dryness needs its own pathway for evergreens.** v4 misses fall 2024 because short, cool Sep–Oct days use little water, so the shortfall in inches stays small.
  The damage mechanism is different: evergreens lose water through their foliage all winter, and soil that was dry going into freeze-up can't
  replace it, so browning appears the next spring. UConn, CAES, Penn State and UNH all reported 2025 winter
  injury and dieback on arborvitae, rhododendron, holly and boxwood, and drought-stressed plants are more susceptible.
  **Build two pathways:** (a) summer water shortfall, Jun–Sep, for all species; (b) dry soil going into winter, Oct–Nov, for evergreens, scored against climatology.
  Pathway (b) also produces a direct instruction: *deep-water evergreens before the ground freezes.*
- **The 10–20% target is reachable, and the fall-2024 case passes**, through the rarity tier. Note what is a design choice and what the data decides:
  the tiers set *how often* a plant is flagged; the weather data decides *which years* it is flagged.
  The tiers must be justified per species from tolerance data and owner field records.
- **Unresolved: soil type barely changes the flags** in any version (sandy 14% vs loam 14%). Soil mainly changes *how fast*
  a plant dries out, which matters most for the watering output. Phase 1 needs a severity measure where
  droughty soils come out worse. Absolute depletion in inches combined with the fall pathway is the first candidate.
- **Overfitting risk:** this is one location and one field observation. More owner observations are the best calibration data available (see 8.6).
- `tree_traits.json` lists arborvitae with drought tolerance **2.7/5**, the same as boxwood and holly. NDSU says it "may not withstand
  extended drought", Morton Arboretum lists *Thuja* as drought-sensitive, and UF rates it moderate. Its shallow roots plus landscape context
  (foundation beds, hedges, small root balls) justify treating it as sensitive in the legacy tiers, whatever its general tolerance score.

### 8.4 Open-Meteo quota and licence
From the official pricing page (open-meteo.com/en/pricing):
- **Free tier: non-commercial use only**, 10,000 calls/day, 5,000/hour, 300,000/month. Weather data is CC BY 4.0, so **attribution is required.**
- **Long requests count as many calls:** each additional 2 weeks of data per location adds a call. The app's 5-year multi-year fetch is
  **about 130 calls** per new location. A 30-year climatology is about **800–900 calls per grid cell.**
- **Commercial use of historical data needs API Professional ($99/month).** API Standard ($29/month) excludes the Historical API.
- While testing here, the second 35-year request returned *"Daily API request limit exceeded"*. This cloud environment probably shares
  its outbound connection with other users, but I can't verify that. The live app on Render may share an outbound address too.
- **Design consequences for Piece 2:** cache the climatology per grid cell, never per request. A one-time fill for CT needs roughly
  150–200 cells × about 850 calls. Alternatively, take climatology from **NOAA nClimGrid** (public domain, monthly ~5 km grid back to 1895,
  mirrored on AWS), keep Open-Meteo for recent daily data only, and stay within free limits.
  **Answered: not commercial (personal use for now)**, so the free tier is fine. If that changes, the free tier's terms no longer cover it.

### 8.5 Watering output: gallons per plant
- Conversion: **1 inch of water over 1 ft² = 0.623 gallons** (UC ANR).
- Gallons = (inches needed to refill the plant's root zone, from the soil-water budget) × 0.623 × watering area in ft².
- Watering area: **dripline area** = π × (canopy spread ÷ 2)². `canopy_spread_feet` is already an input. This fits shrubs and
  small trees, whose roots extend to and past the dripline (NDSU for arborvitae; ARS and extension for rhododendron).
- Large trees: cross-check against extension rules of 5–15 gallons per inch of trunk diameter per watering (MSU ~10, USU 10–12,
  UC 10–15, UF ~5, USFS 3–5 on sand). Report the smaller of the two, flagged as "per watering", with how often to repeat.
- Apply just outside the trunk across the dripline, slowly (Colorado State, UF).
- Fall pathway output: "Before ground freeze (typically late Nov in CT), apply X gallons over Y ft²."

### 8.6 What would improve calibration most
Owner field records, even rough ones: **species × year × what was seen** (e.g. "2025: arborvitae dieback, most sites; red oak, none;
sugar maple, scorch on street trees"). Ten to twenty such rows become the pass/fail cases for Piece 1. They are worth more than further tuning on weather data.

### 8.7 Owner field observations, round 2 (fall-2024 drought)
- **Arborvitae hedgerows along a woods edge**, competing with larger shade trees, showed **significantly more dieback** than the
  same hedges away from the edge. The owner saw this **reliably and repeatedly**.
- **Little other species-specific dieback** was noticed that year. This is soft negative evidence, from memory: maples, oaks and other
  evergreens were not clearly hit. It agrees with the prototype (maple and oak not flagged for 2024). It argues for keeping the fall
  pathway's frequent tier for shallow-rooted sensitive evergreens (arborvitae, rhododendron), and for not applying it to every evergreen
  until more evidence exists. Penn State did report 2025 winter injury on holly and boxwood, so this is unsettled.

**The current model gets the woods-edge case backwards.** In `src/lidar_context.py`:
- An arborvitae (shade tolerance 3.5/5) in **deep shade** gets `et0_multiplier ×0.85`, *less* drought demand, and is noted as
  "well suited to shaded microclimate".
- A **suppressed** canopy position (overtopped by taller neighbours) only slows recovery (×0.78) and adds a flat light penalty.
- Nothing reduces the **water available** to a plant that shares its root zone with large trees.

So a woods-edge hedge currently scores as *less* drought-exposed than an open one, which is the opposite of what the owner sees.

**Likely mechanism (not source-checked this session; verify before building):** large neighbouring trees root well beyond their
crowns and draw down the same shallow soil the hedge depends on. Deciduous neighbours keep transpiring through September and early
October, the exact window of the 2024 drought, and their canopies also intercept part of each rainfall. The hedge enters winter drier
than an open-site hedge.

**Design change (Piece 4 soil-water budget, feeding Piece 3):** add a root-competition modifier. When LiDAR, already in the app via
`lidar_neighbor_max_ft` and canopy position, or a manual input shows the plant sits within the root zone of substantially taller trees,
shrink its effective root-zone water and/or add the neighbours' extra withdrawal. Do **not** treat shade as protective for water
balance when it comes from overtopping trees. Shade from a building is a different case. Pass/fail case for Piece 1: a woods-edge
arborvitae must score worse than an open-site arborvitae for fall 2024.

## 9. Caveats on this review

- ET₀ in the §3 station test is Hargreaves. Re-run on Open-Meteo ERA5 with FAO-56 ET₀ and soil moisture (§8.1) gave the same result (99%), but for one location only.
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
- Open-Meteo pricing, quotas, call weighting, commercial licence — [open-meteo.com/en/pricing](https://open-meteo.com/en/pricing), [terms](https://open-meteo.com/en/terms)
- 2025 winter injury on ornamentals (arborvitae, rhododendron, holly, boxwood) — [Penn State Extension](https://extension.psu.edu/winter-injury-observed-in-ornamental-plantings), [UConn Home & Garden 2025](https://homegarden.cahnr.uconn.edu/2025/05/10/spring_issues/), [CAES: Winter injury and drying of rhododendron](https://portal.ct.gov/CAES/Fact-Sheets/Plant-Pathology/Winter-Injury-and-Drying-of-Rhododendron), [UNH Extension](https://extension.unh.edu/node/6120)
- Drought damage showing up a year later, shallow-rooted broadleaf evergreens — [Missouri IPM](https://ipm.missouri.edu/meg/2022/8/droughtInjury-DT), [Univ. of Delaware 2025](https://www.udel.edu/academics/colleges/canr/news/2025/june/drought-damage-disease-or-both.html), [UMass arborvitae](https://www.umass.edu/agriculture-food-environment/landscape/fact-sheets/arborvitae-needle-blight)
- Fall watering against winter desiccation — [Wisconsin Extension](https://hort.extension.wisc.edu/articles/keep-watering-in-fall-to-protect-evergreens-from-winter-burn), [Purdue](https://www.purdue.edu/hla/sites/yardandgarden/water-now-to-minimize-winter-injury/)
- Rooting depth — [American Rhododendron Society](https://rhododendron.org/irrigation.htm), [NDSU arborvitae](https://www.ag.ndsu.edu/trees/handbook/th-3-149.pdf), [Morton Arboretum](https://mortonarb.org/?p=4240), [UF Thuja occidentalis](https://hort.ifas.ufl.edu/database/trees/THUOCCA.pdf)
- Watering volumes — [UC ANR dripline method](https://ucanr.edu/sites/UrbanHort/Water_Use_of_Turfgrass_and_Landscape_Plant_Materials/Estimating_Water_Requirements_of_Landscape_Trees), [MSU](https://www.canr.msu.edu/hrt/uploads/535/78626/FAQs-for-Helping-Your-Trees.pdf), [USU](https://extension.usu.edu/yardandgarden/research/how-much-water-do-landscape-trees-require), [UF IFAS](https://gardeningsolutions.ifas.ufl.edu/plants/trees-and-shrubs/trees/tree-care-during-drought), [USFS](https://research.fs.usda.gov/sites/default/files/2024-05/iitf-irrigation-fs.pdf), [Colorado State](https://extension.colostate.edu/?p=17057)
- Weather data: [Open-Meteo ERA5](https://open-meteo.com/) (CC BY 4.0)
