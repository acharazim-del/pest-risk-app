# Turf Insect Model Framework

## Purpose
This document defines the standard for adding turfgrass insect models (e.g., White Grubs, Chinch Bugs, Weevils) to the B.L.A.S.T. dashboard. These models are fundamental to golf course and sports turf management.

---

## 🏗️ System Architecture

### Components
1. **pest_registry.json** - Configuration data (thresholds, model type `gdd`)
2. **insects.py** - Risk calculation logic (in `src/pest_models/`)
3. **app.py** - Model registration and mapping
4. **weather_service.py** - Provides daily summary data (GDD accumulation)

---

## 🔬 Conceptual Framework

Turf insect models are almost exclusively **GDD-Based**. They predict life stages (Egg, Larva, Pupa, Adult) based on heat unit accumulation.

### Core Drivers
1.  **Growing Degree Days (GDD):** Accumulation of heat units above a base temperature (usually 50°F for turf pests).
2.  **Base Temperature:** 50°F is standard for most turf insects (C3 grasses region).
3.  **Life Cycle Complexity:**
    *   *Single Peak* (e.g., Annual Bluegrass Weevil - spring generation)
    *   *Bi-Modal* (e.g., Black Turfgrass Ataenius - two distinct generations)
    *   *Overlapping* (e.g., Chinch Bug - continuous reproduction)

---

## 📚 Research Requirements

### Verified Sources
Prioritize extension services with strong turf entomology programs:
1.  **Rutgers University** (Dr. Albrecht Koppenhöfer)
2.  **UMass Extension** (Dr. Pat Vittum - *Turfgrass Insects of the US and Canada*)
3.  **Penn State Extension**
4.  **University of Rhode Island**
5.  **Michigan State University** (GDD Tracker - Dr. Dave Smitley)

### Required Data Points
*   **Scientific Name:** (e.g., *Popillia japonica*)
*   **Base Temperature:** 50°F (Verify if 55°F is used for some weevils)
*   **Key Thresholds:**
    *   Adult Emergence (Mapping out flight/mating)
    *   Peak Egg Laying (Preventative targeting)
    *   First Instar Larvae (Curative targeting - most vulnerable)
    *   Late Instar Larvae (Damage visible, difficult to control)

---

## ⚙️ Model Logic & Implementation

### 1. Registry Entry Format (`pest_registry.json`)

```json
{
  "id": "white_grub",
  "name": "White Grub",
  "category": "insect",
  "pest_type": "turfgrass",
  "model_type": "gdd",
  "life_cycle_type": "single_generation",
  "data_requirements": {
    "gdd_base": 50
  },
  "thresholds": {
    "low": {"min": 0, "max": 900},
    "moderate": {"min": 900, "max": 1000},  // Adult Flight
    "high": {"min": 1000, "max": 1800},     // Egg Lay/Young Larvae
    "low_late": {"min": 1800, "max": 9999}
  },
  "notes": "Preventative window: 1000-1500 GDD. Curative: Late August/September."
}
```

### 2. Risk Function Logic (`insects.py`)

Models track accumulated GDD against life stages.

#### Example: White Grub (Single Generation)
```python
def white_grub_risk(station_id, target_date=None):
    gdd = get_cumulative_gdd(50, station_id, target_date)
    
    if 1000 <= gdd <= 1800:
        return 3, f"White Grub Peak Risk (Young Larvae) (GDD={gdd})"
    if 900 <= gdd < 1000:
        return 2, f"White Grub Adult Flight/Mating (GDD={gdd})"
        
    return 1, f"Low Grub Activity (GDD={gdd})"
```

---

## 📋 Quality Checklist

- [ ] **Region Match:** Are the GDD thresholds valid for the Northeast? (Southern vs Northern thresholds differ).
- [ ] **Treatment Window:** Does the "High Risk" correspond to the optimal treatment window (e.g., egg hatch)?
- [ ] **Species ID:** Is the model for Japanese Beetle, European Chafer, or Asiatic Garden Beetle? (They differ slightly). "White Grub" complex averaging is acceptable but note it.

---

## 🚦 Common Pitfalls

1.  **The "July Effect":** Many turf insects hit peak activity in July. Ensure the model differentiates between "Adults flying" (low damage) and "Larvae feeding" (high damage).
2.  **Drought Dormancy:** White grubs dive deeper in dry soil. GDD might say "High Risk", but if it's a drought, damage might be delayed.
3.  **Generational Confusion:** Don't mix up Gen 1 and Gen 2 thresholds for bi-modal pests like Ataenius.

---

## 📝 Maintenance

*   **Product Timing:** As new insecticides (e.g., Acelepryn) change optimum timing (e.g., earlier application), update notes/thresholds to reflect modern BMPs.
*   **Climate Shift:** Warmer springs might shift phenology faster than GDD models predict if photoperiod is also a factor. Monitor for "early" outbreaks.
