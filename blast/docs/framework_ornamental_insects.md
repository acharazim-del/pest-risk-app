# Ornamental Insect Model Framework

## Purpose
This document defines the standard for adding ornamental tree/shrub insect models (e.g., Winter Moth, Lace Bugs, Scale, Mites) to the B.L.A.S.T. dashboard. These models help arborists and landscapers time treatments effectively.

---

## 🏗️ System Architecture

### Components
1. **pest_registry.json** - Configuration data (thresholds, model type `gdd`)
2. **insects.py** - Risk calculation logic (in `src/pest_models/`)
3. **app.py** - Model registration and mapping
4. **weather_service.py** - Provides daily summary data (GDD accumulation)

---

## 🔬 Conceptual Framework

Ornamental insect models are primarily **GDD-Based**, similar to turf insects. However, they rely heavily on **Plant Phenology** (Bloom Time) as a biological cross-check.

### Core Drivers
1.  **Growing Degree Days (GDD):** Accumulation of heat units above a base temperature (usually 50°F).
2.  **Base Temperature:** Most temperate ornamental pests use Base 50°F, but some (e.g., Mountain Pine Beetle) might differ.
3.  **Phenological Indicators:** (e.g., "Egg hatch coincides with Saucer Magnolia bloom").
4.  **Generations:** Many ornamental pests have distinct generations (e.g., Boxwood Leafminer) or are single-generation (Winter Moth).

---

## 📚 Research Requirements

### Verified Sources
Prioritize extension services with strong woody ornamental programs:
1.  **UMass Extension** (Landscape, Nursery, Urban Forestry) - *Excellent for New England*
2.  **Cornell University** (Branching Out)
3.  **University of Maryland Extension** (IPM Reports)
4.  **Ohio State University** (Phenology Calendar)

### Required Data Points
*   **Scientific Name:** (e.g., *Operophtera brumata*)
*   **Base Temperature:** (Usually 50°F, verify)
*   **Key Thresholds:**
    *   Egg Hatch (Start of risk for many)
    *   Crawler Stage (Scale insects - highly vulnerable period)
    *   Adult Emergence (Moths/Beetles)
*   **Host Plants:** (e.g., Oaks, Maples, Azaleas)

---

## ⚙️ Model Logic & Implementation

### 1. Registry Entry Format (`pest_registry.json`)

```json
{
  "id": "winter_moth",
  "name": "Winter Moth",
  "category": "insect",
  "pest_type": "ornamental",
  "model_type": "gdd",
  "life_cycle_type": "single_generation",
  "data_requirements": {
    "gdd_base": 50
  },
  "thresholds": {
    "low": {"min": 0, "max": 20},
    "moderate": {"min": 20, "max": 50}, // Egg Hatch
    "high": {"min": 50, "max": 400},    // Peak Larval Feeding
    "low_late": {"min": 600, "max": 9999}
  },
  "notes": "Egg hatch coincides with Red Maple bloom and McIntosh apple green tip."
}
```

### 2. Risk Function Logic (`insects.py`)

Models track accumulated GDD against life stages.

#### Example: Winter Moth (Single Generation)
```python
def winter_moth_risk(station_id, target_date=None):
    gdd = get_cumulative_gdd(50, station_id, target_date)
    
    if 50 <= gdd <= 400:
        return 3, f"Winter Moth Larval Feeding Active (GDD={gdd})"
    if 20 <= gdd < 50:
        return 2, f"Winter Moth Egg Hatch Beginning (GDD={gdd})"
        
    return 1, f"Low Risk (GDD={gdd})"
```

---

## 📋 Quality Checklist

- [ ] **Phenology Match:** Does the GDD range align with key plant indicators (e.g., Forsythia bloom)?
- [ ] **Target Stage:** Does the "High Risk" window target the vulnerable life stage (e.g., young larvae, crawlers)?
- [ ] **Climate Validity:** Is the model data from a similar hardiness zone (e.g., Zone 6/7)?
- [ ] **Hosts:** Are susceptible hosts listed?

---

## 🚦 Common Pitfalls

1.  **Scale Crawlers:** Scale insects are ONLY vulnerable during the "crawler" stage (often brief, 1-2 weeks). The model must pinpoint this window accurately.
2.  **Mite Flare-ups:** Mites (e.g., Spruce Spider Mite) often flair in *cool* seasons (Spring/Fall). Don't assume high summer GDD = high risk.
3.  **Phenology Lag:** Urban heat islands can accelerate phenology by 1-2 weeks vs rural areas. Dashboard location accuracy handles this via GDD, but be aware of microclimates.

---

## 📝 Maintenance

*   **Observation Feedback:** If users report "crawler hatch was early", re-verify the GDD threshold.
*   **New Pests:** Invasive species (e.g., Spotted Lanternfly) require rapid model updates as research emerges.
