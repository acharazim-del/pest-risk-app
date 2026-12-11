# Growing Degree Days (GDD) Reference

## Overview

Growing Degree Days (GDD), also known as heat units or thermal units, are a measure of accumulated heat over time that quantifies the relationship between temperature and biological development. This environmental metric is fundamental to understanding and predicting the phenology (life cycle timing) of insects, plants, and other temperature-dependent organisms.

## Why GDD for Pest Management?

Traditional calendar-based approaches to pest management are unreliable because:
- Insect development is **temperature-dependent**, not date-dependent
- Warm springs accelerate development; cool springs delay it
- The same pest may emerge weeks apart in different years

**GDD provides a biological clock** that accounts for temperature variations, enabling:
- Accurate prediction of pest life stages (egg hatch, larval feeding, adult emergence)
- Precise timing of monitoring and control interventions
- Reduced unnecessary pesticide applications
- More effective integrated pest management (IPM)

## Core Concepts

### Base Temperature (Tbase)
The **minimum temperature** below which an organism does not develop. For most turfgrass insects, the base temperature is **50°F (10°C)**. No development occurs below this threshold.

### Biofix
The **starting point** for accumulating GDD, typically:
- A biological event (e.g., first adult flight, egg hatch)
- A calendar date (e.g., January 1st for cumulative annual GDD)

For our pest models, we use **January 1st** as the biofix for calculating cumulative annual GDD.

### Upper Threshold (Tupper)
The **maximum temperature** above which development does not increase further (often 86°F/30°C for insects). Some models apply this; others do not.

## Calculation Methods

### 1. Simple Average Method (Most Common)

**Formula:**
```
Daily GDD = max(0, ((Tmax + Tmin) / 2) - Tbase)
Cumulative GDD = Sum of Daily GDD from biofix to target date
```

**Steps:**
1. Get daily maximum (Tmax) and minimum (Tmin) temperatures
2. Calculate average temperature: `(Tmax + Tmin) / 2`
3. Subtract base temperature (typically 50°F)
4. If result is negative, use 0 (no development that day)
5. Sum all daily GDD values from January 1 to your target date

**Example (Tbase = 50°F):**
- Day 1: Tmax = 75°F, Tmin = 55°F → Avg = 65°F → GDD = 65 - 50 = **15**
- Day 2: Tmax = 80°F, Tmin = 60°F → Avg = 70°F → GDD = 70 - 50 = **20**
- Day 3: Tmax = 45°F, Tmin = 35°F → Avg = 40°F → GDD = max(0, 40 - 50) = **0**
- **3-Day Cumulative GDD = 15 + 20 + 0 = 35**

### 2. Modified Average Method (Baskerville-Emin)

Same as simple average, but temperatures are clipped to thresholds **before** averaging:

**Formula:**
```
Tmax_adj = min(Tupper, max(Tbase, Tmax))
Tmin_adj = min(Tupper, max(Tbase, Tmin))
Daily GDD = ((Tmax_adj + Tmin_adj) / 2) - Tbase
```

**When to use:** When daily temperatures frequently fall below the base or exceed the upper threshold.

**Example (Tbase = 50°F, Tupper = 86°F):**
- Tmax = 92°F, Tmin = 48°F
- Adjusted: Tmax_adj = 86°F, Tmin_adj = 50°F
- Avg = (86 + 50) / 2 = 68°F
- GDD = 68 - 50 = **18**

### 3. Single Sine Method

Uses a sine wave to model temperature fluctuation throughout the day. More accurate but computationally complex. Rarely used for simple pest models.

## Application to Turfgrass Pests

### Common Base Temperatures
- **Base 50°F (10°C)**: Most turfgrass insects (cutworm, armyworm, white grub, ataenius, chinch bug)
- **Base 32°F (0°C)**: Cool-season turf diseases
- **Base 60°F (15.6°C)**: Warm-season diseases

### Typical GDD Thresholds (Base 50°F)

| Pest | Emergence/Egg Hatch | Peak Activity | Notes |
|------|-------------------|---------------|-------|
| **Black Cutworm** | 300 GDD | 300-900 GDD | Monitor pheromone traps |
| **Fall Armyworm** | 250 GDD | 250-800 GDD | Gregarious larval feeding |
| **Black Turfgrass Ataenius** | 200 GDD | 200-500 GDD | Adult flight & egg-laying |
| **Japanese Beetle (White Grub)** | 900 GDD | 900-1500 GDD | Adult flight peak ~1000 GDD |
| **Chinch Bug** | 500 GDD | 500+ GDD | Two generations in warm climates |

### Regional Considerations

**Connecticut & Southern New England:**
- First GDD accumulation begins mid-March to early April
- Typical GDD by date (Hamden, CT - Base 50°F):
  - **May 1**: ~100-200 GDD
  - **June 1**: ~400-600 GDD
  - **July 1**: ~900-1200 GDD
  - **August 1**: ~1500-1900 GDD
  - **September 1**: ~2100-2500 GDD

## Data Sources for GDD

### 1. Historical Temperature Data
- **Open-Meteo Archive API**: Global coverage, 1940-present, free
- **NOAA NCDC**: U.S. weather stations, comprehensive but requires API key
- **State Climate Offices**: Often provide local GDD calculators

### 2. Real-Time Monitoring
- **NEWA (Network for Environment and Weather Applications)**: Northeast coverage
- **State Extension Weather Networks**: Connecticut has CAES weather stations
- **Personal Weather Stations**: Increasingly accurate consumer options

## Limitations and Considerations

1. **Temperature is not the only factor**: Moisture, photoperiod, and host availability also affect development
2. **Geographic validation**: GDD models developed in one region may need adjustment for others
3. **Species variation**: Different populations may have slightly different thresholds
4. **Microclimate effects**: Turf surface temperatures can differ significantly from air temperatures
5. **Model simplicity**: Real development is not perfectly linear with temperature

## Best Practices

1. **Use local weather data** when possible (within 5-10 miles)
2. **Validate GDD predictions** with field observations
3. **Combine with scouting**: GDD tells you when to look, scouting confirms presence
4. **Document biofix dates**: For multi-generation pests, record first emergence
5. **Adjust thresholds locally**: Fine-tune models based on your experience

## References and Further Reading

### Connecticut Sources
- **UConn Extension**: Integrated Pest Management for Turfgrass
  - https://ipm.uconn.edu/
- **Connecticut Agricultural Experiment Station (CAES)**: Weather data and GDD tracking
  - https://weather.caes.uconn.edu/

### Southern New England Sources
- **UMass Extension**: Turfgrass IPM and GDD Models
  - https://ag.umass.edu/landscape/turfgrass
- **University of Rhode Island**: Turfgrass Management Program
  - https://web.uri.edu/turf/

### National Sources
- **Michigan State University GDD Tracker**: Interactive GDD calculator
  - https://gddtracker.msu.edu/
- **USDA NRCS**: Plant hardiness and GDD mapping
- **University Extension Programs**: Most land-grant universities offer GDD resources

## Implementation in This System

Our pest dashboard uses the **Simple Average Method** with:
- **Base Temperature**: 50°F for all insect pests
- **Biofix**: January 1st (annual cumulative)
- **Temperature Source**: Open-Meteo Archive API
- **Calculation**: Daily GDD summed from Jan 1 to target date

### Code Reference
See [`tools/calculate_gdd.py`](file:///c:/Users/Andrew/.gemini/antigravity/scratch/blast_project/tools/calculate_gdd.py) for implementation details.

---

**Document Purpose**: This reference serves as the authoritative source for GDD methodology in this project. When encountering GDD-related bugs or questions, consult this document first to ensure consistent understanding and implementation.
