# Project Constitution

> **⚠️ BEFORE MAKING ANY CODE CHANGES:** Read `docs/SECURITY_POLICY.md`.
> It contains mandatory security rules that must not be violated without
> explicit user approval. See `.agent/workflows/security-check.md` for
> the full review process.

## 1. Data Schema
```json
{
  "tree": {
    "species": "string",
    "dbh_inches": "number",
    "height_feet": "number",
    "canopy_spread_feet": "number",
    "condition_score": "integer (1-5)",
    "location": {
      "latitude": "number",
      "longitude": "number"
    },
    "context_factors": {
      "proximity_to_roadway": "integer (0=None, 1=Mild, 2=Mod, 3=Extreme)",
      "proximity_to_structure": "integer (0=None, 1=Mild, 2=Mod, 3=Extreme)",
      "rootzone_disturbance": "integer (0=None, 1=Mild, 2=Mod, 3=Extreme)",
      "notes": "string"
    }
  },
  "environmental_data": {
    "recent_precipitation": "number (inches)",
    "temperature": "number (Fahrenheit)",
    "humidity": "number (percent)",
    "wind_speed": "number (mph)",
    "forecast_short_term": "string (summary)",
    "forecast_long_term": "string (summary)",
    "drought_index": "number"
  },
  "risk_assessment": {
    "drought_susceptibility": "number (0-10)",
    "pest_risk_analysis": "string",
    "aggregated_risk_score": "number (0-10)",
    "risk_level": "string (Low, Moderate, High, Critical)",
    "recommendations": "string"
  }
}
```

## 2. Behavioral Rules
- **Input Validation:** Ensure strict types for `dbh_inches`, `height_feet`, and `condition_score` (1-5).
- **External Data:** Weather data must be fetched from a reliable public API (e.g., Open-Meteo).
- **Output:** Final output must be a readable "Printout Style" sheet (Markdown/HTML).
- **Pest Data:** Use available static databases or knowledge-based inference for MVP.

## 3. Architectural Invariants
- **Layer 1 (Architecture):** Risk Calculation Logic (Drought + Structure + Pest).
- **Layer 2 (Navigation):** User Input -> Fetch Data -> Analyze -> Report.
- **Layer 3 (Tools):** Weather Fetcher, Risk Calculator, Report Generator.
- **Data-First:** Adhere strictly to the JSON schema for data passing.
