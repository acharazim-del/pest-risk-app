# Phase 3: Customer & Property Integration (Ideation)

This phase focuses on scaling the system from a general tool to a **Property-Specific Management Platform**.

## 1. Customer Property Database
**Goal:** Tailor risk assessments to specific client properties based on their unique landscape assets.

### Data Structure
- **Property Profile:**
    - **Location:** Address & Zip Code (Keys for weather data).
    - **Assets:** `Plant Host List` (Inventory of trees/turf/shrubs).
    - **Management:** `Current Treatment Program` (What is being applied and when).
    - **Contacts:** Property Manager / Owner details.

### Logic Flow
1. **Weather Mapping:** 
   - Auto-link property Zip Code to the nearest reliable weather supply/station.
2. **Relevance Filter:** 
   - Only monitor pests that target the species in the `Plant Host List`.
   - *Example:* If a property has no Hemlocks, suppress HWA and Elongate Scale risks.
3. **Treatment Thresholds:** 
   - Define specific thresholds based on the `Current Treatment Program`.
   - *Example:* "If on 'Gold Program', notify when Grub risk is High."

## 2. Customer-Specific Notifications
**Goal:** Granular alerting for property managers managing multiple sites.

### Configuration
- **Scope:** One setup page per customer/property.
- **Triggers:**
    - "Notify me when *[Property Name]* reaches [Threshold] for [Pest]."
    - "Notify me when a treatment application is due based on GDD."
- **Routing:**
    - Send alerts to the specific technician or manager assigned to that property.

## 3. Ground Truthing Integration
**Goal:** Leverage field observations to validate models and trigger property-specific actions.
**Workflow:**
- Technician logs "Cutworm observed at Property X" via mobile interface.
- System records observation in Property Database.
- **Immediate Effect:** Overrides model risk to HIGH for that property.
- **Feedback Loop:** Compares observation date vs. Model prediction to tune local offsets.

## 4. Future Integration
- **Route Optimization:** Group properties with similar risk triggers for efficient treatment routing.
- **Automated Upsell:** "High Grub risk detected at [Property]. Send proposal for curative treatment?"
