# Phase 2: From Observation to Action (Ideation Framework)

The current dashboard provides **Predictive Intelligence** (Weather + Models).
The next phase should focus on **Operational Execution** (Validation + Action).

## 1. Active Monitoring (Push vs. Pull)
Currently, the user must visit the dashboard to check risk.
**Goal:** The system should notify the user when action is required.
**Framework:**
- **Trigger Logic:**
    - Default: Notification sent when risk reaches **HIGH**.
    - Customizable: Setup page to select specific pests for **MEDIUM** risk alerts.
- **Action:**
    - **Channels:** Email and SMS (Future: Push, Webhook).
    - **Frequency:** 
        - *Instant:* Immediately when threshold is crossed.
        - *Digest:* Morning/Evening roundup of all current risks + initial trigger time.
- **Configuration UI:** "Notification Setup" page to manage thresholds, channels, and frequency.
- **Content:** "Dollar Spot reached HIGH risk at 2:00 PM. Probability >80%."

## 2. Hyper-Local Calibration
**Goal:** Refine weather data for specific site conditions.
**Framework:**
- **Micro-climates:** Define "shade" vs. "sun" zones.
- **Sensors:** Integration with on-site weather stations (Davis, Spectrum) instead of API.
- **Soil Sensors:** Use actual soil moisture/temp instead of estimated.

## 3. Decision Support System (DSS)
**Goal:** Recommending *solutions* based on existing company frameworks.
**Context:** User has extensive existing resources:
- Materials list & mixing ratios.
- Named treatment frameworks.
- Timing calendar with available application weeks.
**Framework:**
- **Rule Engine:** Map simple Pest/Risk triggers to the existing "Named Treatments".
- **Timing Check:** Verify if the current week allows the recommended treatment.
- **Output:** Generate a specific tank mix recommendation (Products + Ratios) for the user to approve.
**Priority:** To be implemented *after* Notification System and Hyper-Local Calibration.

---
**Recommended Immediate Next Step:**
Start with **Active Monitoring (Alerting System)**. This provides immediate value by pushing critical information to the user without requiring manual checks.
