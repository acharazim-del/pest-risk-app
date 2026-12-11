# Ornamental Disease Model Framework

## Purpose
This document defines the standard for adding ornamental tree and shrub disease models to the B.L.A.S.T. dashboard. It ensures that all disease models are biologically accurate, consistent, and validated for the Northeastern US climate.

---

## 🏗️ System Architecture

### Components
1. **pest_registry.json** - Configuration data (thresholds, model type `environmental`)
2. **diseases.py** - Risk calculation logic (in `src/pest_models/`)
3. **app.py** - Model registration and mapping
4. **weather_service.py** - Provides hourly environmental data (Temp, RH, Leaf Wetness)

### Data Flow
```
Open-Meteo API → WeatherService (Hourly Data) → diseases.py (Risk Logic) → Dashboard
```

---

## 🔬 Conceptual Framework

Ornamental disease models in this system are primarily **Environmental/Weather-Based**, not GDD-based. They predict infection risk based on short-term weather history (past 24-120 hours).

### Core Drivers
1.  **Leaf Wetness Duration (LWD):** The critical factor for fungal spore germination.
    *   *Proxy:* We estimate LWD as hours with Relative Humidity > 90% (unless sensor data available).
2.  **Temperature during Wetness:** Fungi have specific optimal temperature ranges for infection.
3.  **Inoculum Potential:** (Optional) Assumed present for risk calculations, but "Biofix" dates (spore release) can be used if known.

---

## 📚 Research Requirements

### Verified Sources
Prioritize extension services in the Northeast/New England region:
1.  **Cornell University** (NEWA Models being the gold standard)
2.  **UMass Extension** (Landscape, Nursery, Urban Forestry)
3.  **Connecticut Agricultural Experiment Station (CAES)**
4.  **Penn State Extension** (Ornamental Diseases)

### Required Data Points
Before adding a disease, you must identify:
*   **Pathogen Name:** (e.g., *Venturia inaequalis*)
*   **Host Plants:** (e.g., *Malus* spp.)
*   **Infection Criteria:** "X hours of wetness at Y temperature"
*   **Model Type:**
    *   *Mills Table (Revised)* - e.g., Apple Scab
    *   *Simple Threshold* - e.g., Dogwood Anthracnose
    *   *Accumulation* - e.g., Severity Value accumulation

---

## ⚙️ Model Logic & Implementation

### 1. Registry Entry Format (`pest_registry.json`)

```json
{
  "id": "apple_scab",
  "name": "Apple Scab",
  "scientific_name": "Venturia inaequalis",
  "model_type": "environmental",
  "category": "disease",
  "pest_type": "ornamental",
  "data_requirements": {
    "temperature": true,
    "humidity": true,
    "historical_days": 5  // Window size needed for calculation
  },
  "model_details": {
    "type": "Modified Mills Table",
    "parameters": {
      "wetness_threshold_light": "Variable based on temp",
      "biofix_required": false
    }
  },
  "enabled": true
}
```

### 2. Risk Function Logic (`diseases.py`)

Models should analyze the last `N` hours of hourly weather data.

#### Example: Apple Scab (Mills Table Approximation)
```python
def apple_scab_risk(station_id, target_date=None):
    # 1. Fetch last 120 hours of data
    weather = get_hourly_data(station_id, hours=120, end_date=target_date)
    
    # 2. Identify Wetness Events
    #    A "Wetness Event" is continuous hours of RH > 90%
    #    (Gap of < 8 hours dry usually counts as continuous for Scab)
    
    current_risk = 0
    max_risk_found = 0
    
    for event in wetness_events:
        avg_temp = event['avg_temp']
        duration = event['hours']
        
        # Mills Table Logic
        if avg_temp >= 61 and avg_temp <= 75:
            if duration >= 9: risk = 1 (Light)
            if duration >= 12: risk = 2 (Moderate)
            if duration >= 18: risk = 3 (Severe)
        elif avg_temp >= 51 and avg_temp <= 60:
             # ... stricter time requirements ...
             
        max_risk_found = max(max_risk_found, risk)
        
    return max_risk_found, "Message..."
```

---

## 📋 Quality Checklist

- [ ] **Valid Source:** Is the logic based on a cited extension model (e.g., Mills, Tomcast)?
- [ ] **Climate Match:** Is the model validated for humid continental climates?
- [ ] **Leaf Wetness:** Are we using the standard system proxy (RH > 90%)?
- [ ] **Time Window:** Does `historical_days` cover the longest required wetness period?
- [ ] **Hosts:** Are the primary host plants clearly listed in the description?

---

## 🚦 Common Pitfalls

1.  **Ignoring Dry Periods:** Some fungi reset if dry for >4 hours; others survive 12+ hours dry. Check the specific biology.
2.  **Temperature Extremes:** Don't assume "warmer is better". Many fungi (e.g., Cool season mildews, Anthracnose) stop growing above 80-85°F.
3.  **Seasonality:** A disease might have perfect weather in October, but if leaves are falling, the risk is irrelevant. Consider adding date-window checks (e.g., "May 1 - Sept 30").

---

## 📝 Maintenance

*   **Review:** Annually check if new resistant cultivars have changed management thresholds.
*   **Calibration:** If users report false positives, consider adjusting the RH threshold for "Wetness" (e.g., move from 90% to 92% or 88%).
