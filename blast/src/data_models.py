from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Location:
    latitude: float
    longitude: float


@dataclass
class ContextFactors:
    proximity_to_roadway: int = 0   # 0=None, 1=Mild, 2=Mod, 3=Extreme
    proximity_to_structure: int = 0
    rootzone_disturbance: int = 0
    notes: str = ""
    # Optional site microclimate / LiDAR-derived inputs
    sun_exposure: str = "unknown"       # unknown | full_sun | part_shade | deep_shade
    canopy_position: str = "unknown"    # unknown | open_grown | dominant | codominant | suppressed
    topo_position: str = "unknown"      # unknown | ridge | slope | flat | depression
    lidar_sun_hours_season: Optional[float] = None
    lidar_open_sky_pct: Optional[float] = None
    lidar_tree_height_ft: Optional[float] = None
    lidar_neighbor_max_ft: Optional[float] = None
    lidar_tpi_m: Optional[float] = None


@dataclass
class Tree:
    species: str
    dbh_inches: float
    height_feet: float
    canopy_spread_feet: float
    condition_score: int  # 1-5
    location: Location
    context_factors: ContextFactors

    def __post_init__(self):
        if not (1 <= self.condition_score <= 5):
            raise ValueError(
                f"Condition score must be between 1 and 5, got {self.condition_score}"
            )


@dataclass
class SoilData:
    map_unit_name: str
    usda_url: str
    soilweb_url: str
    details: str = ""
    sand_pct: float = 0.0
    clay_pct: float = 0.0
    aws_0_100: float = 0.0          # Available Water Storage in top 100cm (cm)
    depth_cm: float = 0.0
    dominant_component: str = ""
    drainage_class: str = ""        # e.g., Well drained, Excessively drained, Poorly drained
    hydrologic_group: str = ""      # A, B, C, D, etc.
    restrictive_layer: str = ""     # e.g., Lithic bedrock, Densic material
    restrictive_depth_cm: Optional[float] = None
    component_summary: str = ""
    mukey: Optional[str] = None


@dataclass
class EnvironmentalData:
    recent_precipitation: float     # 60-day total precipitation (inches)
    temperature: float              # Current / target-date temp (°F)
    humidity: float                 # Current / target-date RH (%)
    wind_speed: float               # Current / target-date wind (mph)
    forecast_short_term: str = ""
    forecast_long_term: str = ""
    drought_index: float = 0.0      # 60-day climatic water balance P - ET0 (inches; negative = deficit)
    forecast_description: str = ""
    soil: Optional[SoilData] = None
    precip_30d: float = 0.0
    et0_30d: float = 0.0
    et0_60d: float = 0.0
    water_balance_30d: float = 0.0
    water_balance_60d: float = 0.0
    soil_moisture_surface: Optional[float] = None  # m³/m³ (0-7cm)
    soil_moisture_root: Optional[float] = None     # m³/m³ (28-100cm or 27-81cm)
    soil_temp_2in: Optional[float] = None          # °F (~6cm / 0-7cm)
    station_id: Optional[str] = None
    target_date: Optional[str] = None


@dataclass
class RiskAssessment:
    drought_susceptibility: float   # 0-10 (includes acute + chronic compounding root stress)
    structural_risk: float          # 0-10
    pest_risk_analysis: str
    pest_risk_score: float          # 0-10
    aggregated_risk_score: float    # 0-10
    risk_level: str                 # Low, Moderate, High, Critical
    recommendations: str = ""
    risk_factors: List[str] = field(default_factory=list)
    advanced_pest_risks: List[str] = field(default_factory=list)
    recent_droughts: List[str] = field(default_factory=list)
    recent_pest_outbreaks: List[str] = field(default_factory=list)
    soil_data: Optional[SoilData] = None
    # Upgraded compounding root-stress & site-context outputs
    soil_risk_score: float = 0.0
    saturation_risk_score: float = 0.0
    root_reserve_pct: float = 100.0
    chronic_root_debt_score: float = 0.0
    multi_year_events: List[Dict[str, Any]] = field(default_factory=list)
    site_context_notes: List[str] = field(default_factory=list)
