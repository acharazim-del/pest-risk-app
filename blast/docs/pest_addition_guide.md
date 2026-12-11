# Pest Addition Guide

## Purpose
This document serves as the authoritative guide for adding new pests to the B.L.A.S.T. pest dashboard. Follow this guide precisely to maintain consistency across all pest entries.

---

## System Architecture Overview

### Components
1. **pest_registry.json** - Central data store for all pest configurations
2. **insects.py** (or diseases.py) - Risk calculation functions
3. **app.py** - Maps pest IDs to risk functions
4. **pest_dashboard.html** - Frontend display (auto-updates from registry)

### Data Flow
```
pest_registry.json → /api/pest-models → Frontend → Display Cards
                  ↓
              insects.py (risk functions)
```

---

## Research Requirements

### Before Adding a Pest

**Required Information:**
1. **Scientific name** - Full taxonomic name (e.g., *Blissus leucopterus*)
2. **Common name** - Regional common name
3. **Life cycle pattern** - Number of generations per year
4. **GDD thresholds** - Specific Growing Degree Day ranges for each life stage
5. **Base temperature** - Developmental threshold (typically 50°F for insects)
6. **Peak activity windows** - When the pest is most active/damaging
7. **Geographic validation** - Ensure model applies to Connecticut/Southern New England
8. **Data sources** - University extension publications (prioritize CT, Southern NE)

### Research Strategy

**Preferred Sources (in order):**
1. **UConn Extension** (Connecticut Agricultural Experiment Station)
2. **UMass Extension** (Massachusetts/Southern New England)
3. **University of New Hampshire Extension**
4. **University of Rhode Island Extension**
5. **Michigan State University GDD Tracker** (if validated for NE use)
6. **Rutgers University Extension**
7. **Penn State Extension**

**Search Terms:**
- "[pest name] GDD growing degree days turfgrass"
- "[pest name] Connecticut New England management"
- "[pest name] generations life cycle Northeast"
- "[pest name] peak activity threshold turfgrass"
- "[pest name] upper threshold end season"

---

## Life Cycle Classification

### Categories

**1. Single Peak**
- **Definition:** One distinct activity window per season
- **Example:** Fall Armyworm (250-900 GDD)
- **Behavior:** High risk has defined upper limit
- **Threshold pattern:** Low → Moderate → High → Moderate → Low

**2. Bi-Modal**
- **Definition:** Two distinct generation peaks with gap between
- **Example:** Black Turfgrass Ataenius (Gen1: 200-550, Gen2: 1200-1800)
- **Behavior:** Two separate high-risk windows
- **Threshold pattern:** Low → High (gen1) → Moderate → High (gen2) → Low

**3. Overlapping**
- **Definition:** Multiple generations with continuous activity throughout season
- **Example:** Hairy Chinch Bug, Black Cutworm
- **Behavior:** High risk typically unlimited (until frost)
- **Threshold pattern:** Low → Moderate → High (continues until season end)

**4. Single Generation**
- **Definition:** One generation per year with defined adult/damage window
- **Example:** Japanese Beetle (900-1800 GDD adult flight)
- **Behavior:** High risk window is finite, drops to low late-season
- **Threshold pattern:** Low → Moderate → High → Moderate (late) → Low (overwinter)

---

## Registry Entry Format

### Required Fields

```json
{
  "id": "pest_id_lowercase",
  "name": "Common Name",
  "scientific_name": "Genus species",
  "description": "Brief 5-10 word description",
  "model_type": "gdd",
  "category": "insect" | "disease",
  "life_cycle_type": "single_peak" | "bi-modal" | "overlapping" | "single_generation",
  "data_requirements": {
    "temperature": true,
    "gdd_base": 50,
    "historical_days": 92
  },
  "thresholds": {
    "low": {
      "min": 0,
      "max": XXX
    },
    "moderate": {
      "min": XXX,
      "max": YYY
    },
    "high": {
      "min": YYY,
      "max": ZZZ
    }
  },
  "data_source": "Institution Name",
  "data_source_url": "https://...",
  "region": "Geographic validation area",
  "notes": "Key biological information with GDD ranges",
  "enabled": true,
  "order": N
}
```

### Field Specifications

#### `id`
- **Format:** All lowercase, underscores for spaces
- **Examples:** `chinch_bug`, `white_grub`, `dollar_spot`
- **Rule:** Must be unique, descriptive, URL-safe

#### `name`
- **Format:** Title case, common name used in region
- **Examples:** "Chinch Bug", "Fall Armyworm", "White Grub"

#### `scientific_name`
- **Format:** *Genus species* or *Genus spp.* if multiple species
- **Examples:** "*Blissus leucopterus*", "*Spodoptera spp.*"

#### `description`
- **Format:** Brief phrase describing primary concern
- **Length:** 5-10 words
- **Examples:** "Turf feeding insect, hot-dry conditions", "Larval feeding on roots"

#### `pest_type`
- **Values:** `turfgrass` or `ornamental`
- **Dashboard Display:** Categories appear side-by-side taking up half the screen each
- **Determines:** Which collapsible section the pest appears in
- **Values:** `single_peak`, `bi-modal`, `overlapping`, `single_generation`
- **Determines:** How thresholds are structured and risk function behavior

#### `data_requirements.gdd_base`
- **Typical values:**
  - **50°F (10°C):** Most turfgrass insects
  - **32°F (0°C):** Cool-season diseases
  - **60°F (15.6°C):** Warm-season diseases
- **Critical:** Must match published research

#### `thresholds`
- **Structure varies by life cycle type:**

**Single Peak / Overlapping:**
```json
"thresholds": {
  "low": {"min": 0, "max": 200},
  "moderate": {"min": 200, "max": 500},
  "high": {"min": 500, "max": 900},
  "moderate_late": {"min": 900, "max": 1200},
  "low_late": {"min": 1200, "max": 9999}
}
```

**Bi-Modal:**
```json
"thresholds": {
  "low": {"min": 0, "max": 200},
  "high_gen1": {"min": 200, "max": 550},
  "moderate": {"min": 550, "max": 1200},
  "high_gen2": {"min": 1200, "max": 1800},
  "low_late": {"min": 1800, "max": 9999}
}
```

**Overlapping (Unlimited):**
```json
"thresholds": {
  "low": {"min": 0, "max": 200},
  "moderate": {"min": 200, "max": 500},
  "high": {"min": 500, "max": 9999}
}
```

#### `notes`
- **Required elements:**
  1. Peak activity GDD ranges
  2. Generation information
  3. Key biological indicators (plant phenology, etc.)
  4. Cultural/IPM context
- **Example:** "Peak larval feeding 250-900 GDD. Activity declines after 900 GDD as early generations mature. Does not overwinter in Northeast."

#### `order`
- **Format:** Integer indicating display order (1, 2, 3...)
- **Convention:** Order by appearance on seasonal calendar

---

## Risk Function Requirements

### Function Structure

**Location:** `src/pest_models/insects.py` (or `diseases.py`)

**Template:**
```python
def pest_name_risk(station_id=None):
    """[Pest Name] - [life cycle description]"""
    gdd = get_cumulative_gdd(BASE_TEMP, station_id)
    
    # Check thresholds from highest to lowest
    if [HIGH_CONDITION]:
        return 3, f"[Pest name] [specific life stage] (GDD={gdd:.0f})"
    if [MODERATE_CONDITION]:
        return 2, f"[Pest name] [activity description] (GDD={gdd:.0f})"
    return 1, f"Low [pest name] pressure (GDD={gdd:.0f})"
```

### Risk Level Guidelines

**Level 3 (High):**
- Peak damage window
- Active feeding/infection period
- Recommended treatment threshold
- **Message format:** Specific, actionable (e.g., "1st gen adult flight & egg-laying")

**Level 2 (Moderate):**
- Approaching peak activity
- Between generations
- Declining but still present
- Late-season reduced activity
- **Message format:** Transitional (e.g., "approaching emergence", "between generations")

**Level 1 (Low):**
- Outside activity window
- Overwintering/dormant
- Below developmental threshold
- **Message format:** Generic (e.g., "Low [pest] pressure")

### Message Content Rules

1. **Always include GDD value:** `(GDD={gdd:.0f})`
2. **Be specific about life stage:** "adult flight", "larval feeding", "egg-laying"
3. **Include generation info for bi-modal:** "1st gen", "2nd gen"
4. **Indicate seasonal context:** "overwintering", "declining activity"

---

## Risk Function Examples by Type

### Single Peak
```python
def armyworm_risk(station_id=None):
    """Armyworm - peak activity 250-900 GDD, declines thereafter"""
    gdd = get_cumulative_gdd(50, station_id)
    if 250 <= gdd <= 900:
        return 3, f"Armyworm peak larval activity (GDD={gdd:.0f})"
    if 900 < gdd <= 1200:
        return 2, f"Armyworm activity declining (GDD={gdd:.0f})"
    if 150 <= gdd < 250:
        return 2, f"Armyworm activity beginning (GDD={gdd:.0f})"
    return 1, f"Low armyworm pressure (GDD={gdd:.0f})"
```

### Bi-Modal
```python
def ataenius_risk(station_id=None):
    """Ataenius - bi-modal with two generation peaks"""
    gdd = get_cumulative_gdd(50, station_id)
    
    # First generation peak (most important)
    if 200 <= gdd <= 550:
        return 3, f"Ataenius 1st gen adult flight & egg-laying (GDD={gdd:.0f})"
    
    # Second generation peak
    if 1200 <= gdd <= 1800:
        return 3, f"Ataenius 2nd gen adult flight (GDD={gdd:.0f})"
    
    # Between generations
    if 550 < gdd < 1200:
        return 2, f"Ataenius between generations (GDD={gdd:.0f})"
    
    # Late season / overwintering
    if gdd > 1800:
        return 1, f"Ataenius overwintering period (GDD={gdd:.0f})"
    
    # Early season
    return 1, f"Outside ataenius activity window (GDD={gdd:.0f})"
```

### Overlapping (Unlimited)
```python
def cutworm_risk(station_id=None):
    """Cutworm - unlimited high risk (multiple overlapping generations)"""
    gdd = get_cumulative_gdd(50, station_id)
    if gdd >= 300:
        return 3, f"Cutworm larval feeding window (GDD={gdd:.0f})"
    if 200 <= gdd < 300:
        return 2, f"Approaching cutworm activity (GDD={gdd:.0f})"
    return 1, f"Outside cutworm window (GDD={gdd:.0f})"
```

---

## App Registration

### Location
`src/app.py` - in the `risk_functions` dictionary

### Process
1. Import the function at top of file:
```python
from .pest_models.insects import (
    cutworm_risk,
    armyworm_risk,
    ataenius_risk,
    white_grub_risk,
    chinch_bug_risk,
    your_new_pest_risk  # Add here
)
```

2. Add to `risk_functions` mapping:
```python
risk_functions = {
    'cutworm': cutworm_risk,
    'armyworm': armyworm_risk,
    'ataenius': ataenius_risk,
    'white_grub': white_grub_risk,
    'chinch_bug': chinch_bug_risk,
    'your_pest_id': your_new_pest_risk,  # Add here
}
```

**Key Rule:** The dictionary key MUST exactly match the `id` field in pest_registry.json

---

## Quality Checklist

### Before Adding a New Pest

- [ ] Researched at least 2 university extension sources
- [ ] Found GDD thresholds specific to Connecticut/Southern New England
- [ ] Identified life cycle type (single peak, bi-modal, overlapping, single generation)
- [ ] Determined appropriate upper limits for high-risk thresholds
- [ ] Documented data sources with URLs
- [ ] Verified base temperature matches published research
- [ ] Created registry entry with all required fields
- [ ] Written risk function matching life cycle type
- [ ] Added function import and mapping to app.py
- [ ] Tested with realistic GDD values from Connecticut
- [ ] Verified messages are specific and actionable

### Testing Values (Hamden, CT baseline)

**Typical GDD50 by date:**
- May 1: ~100-200 GDD
- June 1: ~400-600 GDD
- July 1: ~900-1200 GDD
- August 1: ~1500-1900 GDD
- September 1: ~2100-2500 GDD

**Use these to validate thresholds align with expected calendar timing**

---

## Common Pitfalls

### ❌ Don't Do This

1. **Upper limit = 9999 for everything**
   - Most pests have defined activity windows
   - Research when activity truly ends

2. **Generic messages without life stage**
   - ❌ "High armyworm risk"
   - ✅ "Armyworm peak larval activity"

3. **Ignoring base temperature differences**
   - Published thresholds may use Base 44.6°F, 50°F, or 60°F
   - Convert if necessary or note in documentation

4. **Calendar-based instead of GDD-based**
   - Pests don't follow calendar dates
   - Always use GDD ranges from research

5. **Missing geographic validation**
   - A model for Texas won't work for Connecticut
   - Verify studies are for similar climate

6. **No references in notes**
   - Every threshold should trace back to source
   - Include key details in notes field

---

## Maintenance

### When to Update

- **New research published** for existing pest
- **User feedback** on threshold accuracy
- **Field observations** conflict with predictions
- **Base temperature corrections** needed
- **Regional validation** issues identified

### Update Process

1. Document reason for change
2. Update `pest_registry.json`
3. Update risk function if logic changes
4. Test with full season GDD range
5. Update notes field with new source
6. Document in version control commit message

---

## References

See also:
- [Growing Degree Days Reference](file:///c:/Users/Andrew/.gemini/antigravity/scratch/blast_project/docs/growing_degree_days_reference.md)
- [GDD Upper Threshold Research](file:///C:/Users/Andrew/.gemini/antigravity/brain/c441593b-b64a-4515-bff3-193afcdda02b/gdd_upper_threshold_research.md)
- [Risk Scoring SOP](file:///C:/Users/Andrew/.gemini/antigravity/brain/c441593b-b64a-4515-bff3-193afcdda02b/risk_scoring_sop.md)

---

**Last Updated:** 2026-02-14  
**Maintained By:** B.L.A.S.T. Development Team
