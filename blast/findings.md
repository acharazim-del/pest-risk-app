# Project Findings & Research

## Initial Setup
- Project initialized using B.L.A.S.T. protocol.
- Identity: System Pilot.

## Discovery Results
- **Goal:** Tree Drought Risk Assessment Tool.
- **Input:** Species, Size (DBH, Height, Spread), Condition (1-5), Location (Lat/Lon), Context (Road, Roots, etc.).
- **Process:** 
    1. Ingest User Data.
    2. Fetch External Data (Precipitation, Drought Index).
    3. Retrieve Species-Specific Risks (Pests, Drought Tolerance).
    4. Calculate Aggregated Risk Score.
- **Output:** "Printout Style" Sheet (Data Summary + Risk Scores).
- **Success Criteria:** Successful generation of a risk report containing weather data, static tree analysis, and a calculated risk score without errors.

## Phase 1 Research
- **Weather API:** Open-Meteo is selected.
    - Endpoints: `/v1/forecast`, `/v1/archive`.
    - Fields: `precipitation`, `temperature_2m`, `windspeed_10m`, `relative_humidity_2m`.
- **Drought Tolerance:** No direct API. Will build a static JSON lookup table (e.g., `drought_tolerance.json`) using robust species lists (e.g., USDA/University Extension data).
- **Pest Data:** USDA APIs are complex/restricted. Strategy: Build a `pest_matrix.json` mapping `Species + Region -> Common Pests`.
