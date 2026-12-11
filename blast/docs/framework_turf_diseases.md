# Turfgrass Disease Model Framework

## Purpose
This document defines the standard for adding turfgrass disease prediction models (e.g., Dollar Spot, Brown Patch, Pythium) to the B.L.A.S.T. dashboard. These models are critical for IPM decisions on golf courses, sports fields, and high-end lawns.

---

## 🏗️ System Architecture

### Components
1. **pest_registry.json** - Configuration data (thresholds, model type `environmental`)
2. **diseases.py** - Risk calculation logic (in `src/pest_models/`)
3. **app.py** - Model registration and mapping
4. **weather_service.py** - Provides hourly environmental data (Temp, RH, Dew Point proxy)

---

## 🔬 Conceptual Framework

Turfgrass disease models differ from ornamental models in their precision and management implications. They often rely on established, peer-reviewed indices (e.g., Smith-Kerns, Fidanza).

### Key Indices & Drivers
1.  **Probability Models:** Many turf models (like Dollar Spot) output a % probability of infection, not just a binary "Wet/Dry".
2.  **Relative Humidity Thresholds:** Often stricter (e.g., >85% or >90%).
3.  **Night-time Temperatures:** Critical for diseases like *Rhizoctonia* (Brown Patch) and *Pythium*.
4.  **Management Context:** Models often assume "susceptible turf". Resistant cultivars may require higher thresholds.

---

## 📚 Research Requirements

### Verified Sources
Prioritize academic turf programs:
1.  **University of Wisconsin-Madison** (Paul Koch / Smith-Kerns Model)
2.  **Rutgers Center for Turfgrass Science**
3.  **NCSU TurfFiles**
4.  **Penn State Center for Turfgrass Science**
5.  **UMass Extension Turf Program**

### Required Data Points
*   **Pathogen Name:** (e.g., *Clarireedia* spp.)
*   **Specific Temperature Range:** Critical minimums/maximums (e.g., "Active > 55°F").
*   **RH Threshold:** The % humidity that triggers sporulation.
*   **Rolling Average Window:** (e.g., "5-day rolling average of mean daily temperature").

---

## ⚙️ Model Logic & Implementation

### 1. Registry Entry Format (`pest_registry.json`)

```json
{
  "id": "dollar_spot",
  "name": "Dollar Spot",
  "scientific_name": "Clarireedia spp.",
  "model_type": "environmental",
  "category": "disease",
  "pest_type": "turfgrass",
  "data_requirements": {
    "temperature": true,
    "humidity": true,
    "historical_days": 5
  },
  "model_details": {
    "type": "Smith-Kerns Model",
    "parameters": {
      "threshold_low": 10,
      "threshold_high": 20
    }
  },
  "enabled": true
}
```

### 2. Risk Function Logic (`diseases.py`)

Models often invoke mathematical formulas (Logistic Regression).

#### Example: Dollar Spot (simplified)
```python
def dollar_spot_risk(station_id, target_date=None):
    # 1. Fetch 5 days of hourly data (120 hours)
    weather = get_hourly_data(station_id, hours=120)
    
    # 2. Calculate daily averages
    daily_avgs = calculate_daily_means(weather)
    
    # 3. Apply Smith-Kerns Formula
    #    Logit = -11.7 + (0.11 * MeanTemp) + (0.10 * AvgRH)
    #    Probability = e^Logit / (1 + e^Logit)
    
    probability = run_smith_kerns(daily_avgs)
    
    if probability > 20%: return 3, "High Risk (>20%)"
    if probability > 10%: return 2, "Moderate Risk (10-20%)"
    return 1, "Low Risk (<10%)"
```

---

## 📋 Quality Checklist

- [ ] **Valid Index:** Is this a recognized model (Smith-Kerns, Nutter, etc.)?
- [ ] **Leaf Wetness:** If leaf wetness is required, is accurate sensor data available? If not, use conservative RH proxies (>85% or >90%).
- [ ] **Dormancy Check:** Does the model account for winter dormancy? (e.g., Dollar Spot requires > 55°F to be active).
- [ ] **Region:** Is the model calibrated for cool-season grasses (Bentgrass/Poa/Fescue)?

---

## 🚦 Common Pitfalls

1.  **Over-predicting in Spring:** Soil temperatures lag behind air temperatures. Early warm days might not trigger soil-borne diseases (like Summer Patch or Fairy Ring) immediately.
2.  **Ignoring Microclimates:** Turf models are highly sensitive to local airflow. A generic weather station might under-report risk for a stagnant green.
3.  **Accumulation vs Event:** Some diseases need *accumulated* stress (Summer Patch), others need a single *event* (Pythium). Know the difference.

---

## 📝 Maintenance

*   **Threshold Adjustment:** Golf course superintendents often "dial in" probability thresholds (e.g., spray at 15% vs 20%) based on their specific site history. Consider making these user-configurable in `settings` table eventually.
