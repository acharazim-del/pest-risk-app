import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .data_models import EnvironmentalData, RiskAssessment, Tree
from .gdd import update_daily_gdd
from .lidar_context import compute_site_light_and_competition_modifiers
from .root_stress import evaluate_compounding_root_stress

logger = logging.getLogger(__name__)


class RiskEngine:
    def __init__(self):
        base_dir = Path(__file__).parent.parent
        self.traits_path = base_dir / "data" / "tree_traits.json"
        self.drought_db_path = base_dir / "data" / "drought_tolerance.json"
        self.pest_db_path = base_dir / "data" / "pest_matrix.json"
        self.pest_lib_path = base_dir / "data" / "pest_library.json"

        self.tree_traits = self._load_json(self.traits_path)
        self.drought_db = self._load_json(self.drought_db_path)
        self.pest_db = self._load_json(self.pest_db_path)
        self.pest_lib = self._load_json(self.pest_lib_path)

    def _load_json(self, path: Path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning("Could not load DB at %s: %s", path, e)
            return []

    def lookup_species_traits(self, species_input: str) -> Dict:
        """
        Matches user input against curated CT tree traits (Niinemets & Valladares 1..5
        scales), preferring exact/longest matches on scientific name, common name, or alias.
        """
        q = (species_input or "").strip().lower()
        best_match = None
        best_score = 0

        for entry in self.tree_traits:
            candidates = [
                entry.get("species", "").lower(),
                entry.get("common_name", "").lower(),
                *[a.lower() for a in entry.get("aliases", [])],
            ]
            for cand in candidates:
                if not cand:
                    continue
                if q == cand:
                    return entry
                if cand in q or q in cand:
                    score = len(cand) + (20 if cand in q else 0)
                    if score > best_score:
                        best_score = score
                        best_match = entry

        if best_match:
            return best_match

        # Fallback to legacy drought_tolerance.json
        for entry in self.drought_db:
            sp = entry.get("species", "").lower()
            cn = entry.get("common_name", "").lower()
            if (sp and sp in q) or (cn and cn in q):
                tol_score = float(entry.get("tolerance_score", 3))
                # Convert legacy 1..10 susceptibility into Niinemets 1..5 tolerance
                nv_drought = max(1.0, min(5.0, 5.5 - 0.5 * tol_score))
                return {
                    "species": entry.get("species", species_input),
                    "common_name": entry.get("common_name", species_input),
                    "habit": "deciduous",
                    "shade_tol": 3.0,
                    "drought_tol": nv_drought,
                    "waterlogging_tol": 1.8,
                    "salt_tol": 2.5,
                    "pests": [],
                    "endemic_pest_level": "Moderate",
                }

        return {
            "species": species_input,
            "common_name": species_input,
            "habit": "deciduous",
            "shade_tol": 3.0,
            "drought_tol": 2.8,
            "waterlogging_tol": 1.8,
            "salt_tol": 2.5,
            "pests": [],
            "endemic_pest_level": "Moderate",
        }

    def calculate_risk(
        self,
        tree: Tree,
        env: EnvironmentalData,
        daily_climate_history: Optional[List[dict]] = None,
    ) -> RiskAssessment:
        factors: List[str] = []
        traits = self.lookup_species_traits(tree.species)

        # 0. LiDAR / Site Light, Competition & Micro-Topography Modifiers
        site_ctx = compute_site_light_and_competition_modifiers(
            tree.context_factors, shade_tol=float(traits.get("shade_tol", 3.0))
        )
        site_notes: List[str] = list(site_ctx["notes"])

        # 1. Multi-Year Compounding Root Stress (5-year Drought + Saturation Debt)
        if daily_climate_history is None and env.station_id:
            try:
                from .weather_service import WeatherService

                ws = WeatherService()
                daily_climate_history = ws.fetch_multiyear_climate(
                    tree.location.latitude,
                    tree.location.longitude,
                    env.station_id,
                    end_date=env.target_date,
                    years=5,
                )
            except Exception as e:
                logger.warning("Multi-year climate fetch skipped: %s", e)
                daily_climate_history = []

        root_state = evaluate_compounding_root_stress(
            daily_climate=daily_climate_history or [],
            soil=env.soil,
            drought_tol=float(traits.get("drought_tol", 2.8)),
            waterlogging_tol=float(traits.get("waterlogging_tol", 1.8)),
            habit=traits.get("habit", "deciduous"),
            dbh_inches=tree.dbh_inches,
            rootzone_disturbance=tree.context_factors.rootzone_disturbance,
            et0_site_multiplier=float(site_ctx["et0_multiplier"]),
            light_recovery_factor=float(site_ctx["recovery_multiplier"]),
            topo_position=str(site_ctx["topo_position"]),
        )

        root_reserve_pct = root_state["root_reserve_pct"]
        chronic_debt_score = root_state["chronic_root_debt_score"]
        if chronic_debt_score >= 2.0:
            factors.append(
                f"Multi-Year Root Reserve Debt: {root_reserve_pct:.0f}% reserve remaining "
                f"(Chronic Debt {chronic_debt_score:.1f}/10)"
            )
        for wf in root_state["whiplash_flags"]:
            factors.append(f"Stress Whiplash: {wf}")

        # 2. Acute Drought + Saturation Root Stress (P - ET0 + Soil Moisture + AWS)
        acute_drought, acute_sat, d_factors = self._calc_acute_moisture_stress(
            tree, env, traits, site_ctx, root_reserve_pct
        )
        factors.extend(d_factors)

        # Combine acute drought/saturation with chronic multi-year fine-root debt & light stress
        # Even if the last 60 days are benign, chronic root debt still surfaces clearly!
        effective_root_stress = max(
            acute_drought + chronic_debt_score * 0.45,
            acute_sat + chronic_debt_score * 0.40,
            chronic_debt_score * 0.85,
        ) + float(site_ctx["chronic_light_penalty"]) * 0.5
        effective_root_stress = min(10.0, round(effective_root_stress, 1))

        # 3. Soil & Site Physical Stress
        soil_score, soil_factors = self._calc_soil_risk(env, traits, site_ctx)
        factors.extend(soil_factors)

        # 4. Structural & CRZ Risk (uses DBH, canopy spread, wind exposure, salt, disturbance)
        struct_score, s_factors = self._calc_structural_risk(
            tree, env, traits, site_ctx, root_reserve_pct
        )
        factors.extend(s_factors)

        # 5. Species Pest & Opportunistic Decline Risk
        pest_score, pest_analysis, p_factors = self._calc_pest_risk(
            tree, traits, effective_root_stress, chronic_debt_score
        )
        factors.extend(p_factors)

        # 6. Update GDD cache (safe no-op if already populated)
        try:
            update_daily_gdd(env.station_id)
        except Exception as e:
            logger.warning("GDD update skipped: %s", e)

        # 7. Compound / Synergistic Risk (Manion's Decline Spiral)
        synergy_score = 0.0
        if effective_root_stress >= 7.5 and pest_score >= 5.0:
            synergy_score = 1.8
            factors.append(
                "SYNERGISTIC DECLINE SPIRAL: Severe Root/Drought Stress + Opportunistic Pests (+1.8)"
            )
        elif effective_root_stress >= 5.0 and pest_score >= 5.0:
            synergy_score = 1.0
            factors.append("Compound Risk: Elevated Root Stress + Pest Pressure (+1.0)")

        # 8. Aggregated Score (0-10)
        # Root/Moisture (40%), Soil (20%), Structural/CRZ (20%), Pest (20%) + Synergy
        total_score = (
            (effective_root_stress * 0.40)
            + (soil_score * 0.20)
            + (struct_score * 0.20)
            + (pest_score * 0.20)
            + synergy_score
        )
        total_score = min(max(total_score, 0.0), 10.0)

        if total_score >= 8.5:
            level = "Critical"
        elif total_score >= 6.5:
            level = "High"
        elif total_score >= 3.8:
            level = "Moderate"
        else:
            level = "Low"

        rec = self._generate_recommendations(
            level,
            effective_root_stress,
            acute_drought,
            acute_sat,
            chronic_debt_score,
            struct_score,
            pest_score,
            site_ctx,
        )

        recent_pests = []
        if any(k in pest_analysis.lower() for k in ("beech leaf", "litylenchus")):
            recent_pests.append("Active CT regional epidemic: Beech Leaf Disease (2020–present)")
        if any(k in pest_analysis.lower() for k in ("spongy moth", "gypsy", "lymantria")):
            recent_pests.append("Regional outbreak history: Spongy Moth defoliation cycles")
        if "emerald ash borer" in pest_analysis.lower():
            recent_pests.append("Active CT epidemic: Emerald Ash Borer")

        return RiskAssessment(
            drought_susceptibility=round(effective_root_stress, 1),
            structural_risk=round(struct_score, 1),
            pest_risk_analysis=pest_analysis,
            pest_risk_score=round(pest_score, 1),
            aggregated_risk_score=round(total_score, 1),
            risk_level=level,
            recommendations=rec,
            risk_factors=factors,
            recent_pest_outbreaks=recent_pests,
            soil_data=env.soil,
            advanced_pest_risks=[],
            recent_droughts=root_state["recent_event_summaries"],
            soil_risk_score=round(soil_score, 1),
            saturation_risk_score=round(acute_sat, 1),
            root_reserve_pct=root_reserve_pct,
            chronic_root_debt_score=chronic_debt_score,
            multi_year_events=root_state["multi_year_events"],
            site_context_notes=site_notes,
        )

    def _calc_acute_moisture_stress(
        self,
        tree: Tree,
        env: EnvironmentalData,
        traits: Dict,
        site_ctx: Dict,
        root_reserve_pct: float,
    ) -> Tuple[float, float, List[str]]:
        factors: List[str] = []
        drought_tol = float(traits.get("drought_tol", 2.8))
        wet_tol = float(traits.get("waterlogging_tol", 1.8))
        habit = traits.get("habit", "deciduous")

        # Species intrinsic base susceptibility (Niinemets 1..5 -> 5.0..1.0 base)
        d_base = max(0.8, 5.2 - 0.85 * drought_tol)
        factors.append(
            f"Species Profile ({traits.get('common_name', tree.species)}): "
            f"Drought Tol {drought_tol:.1f}/5, Waterlogging Tol {wet_tol:.1f}/5, "
            f"Shade Tol {traits.get('shade_tol', 3.0):.1f}/5"
        )

        # Determine if currently leaf-on growing season (Apr-Oct)
        month = 7
        if env.target_date:
            try:
                month = int(env.target_date.split("-")[1])
            except Exception:
                pass
        is_growing = 4 <= month <= 10

        # Adjust water balance by site solar exposure (ET0 multiplier)
        et0_mult = float(site_ctx["et0_multiplier"])
        adj_wb_60 = env.recent_precipitation - (env.et0_60d * et0_mult)
        adj_wb_30 = env.precip_30d - (env.et0_30d * et0_mult)

        # Normalize deficit against site soil AWS (in inches: cm / 2.54)
        aws_in = (env.soil.aws_0_100 / 2.54) if (env.soil and env.soil.aws_0_100 > 0) else 4.5
        deficit_ratio = (-adj_wb_60 / max(1.5, aws_in)) if adj_wb_60 < 0 else 0.0

        d_score = d_base * (0.35 if (not is_growing and habit == "deciduous") else 0.70)
        sat_score = 0.0

        if is_growing or habit == "evergreen":
            # Acute Drought from Climatic Water Balance (P - ET0) & Soil AWS
            if env.et0_60d > 0:
                if adj_wb_60 <= -5.0 or deficit_ratio >= 1.25:
                    d_score += 4.0
                    factors.append(
                        f"Severe 60d Water Deficit (P-ET₀={adj_wb_60:+.2f}\", {deficit_ratio:.1f}× soil AWS) (+4.0)"
                    )
                elif adj_wb_60 <= -3.0 or deficit_ratio >= 0.80:
                    d_score += 2.6
                    factors.append(
                        f"Moderate 60d Water Deficit (P-ET₀={adj_wb_60:+.2f}\") (+2.6)"
                    )
                elif adj_wb_60 <= -1.5 or adj_wb_30 <= -1.8:
                    d_score += 1.3
                    factors.append(
                        f"Mild Water Deficit (30d={adj_wb_30:+.2f}\", 60d={adj_wb_60:+.2f}\") (+1.3)"
                    )
            else:
                # Fallback if ET0 missing
                if env.recent_precipitation < 2.5:
                    d_score += 3.0
                    factors.append(f"Low 60d Precip ({env.recent_precipitation:.1f}\") (+3.0)")
                elif env.recent_precipitation < 4.5:
                    d_score += 1.8
                    factors.append(f"Below-Normal 60d Precip ({env.recent_precipitation:.1f}\") (+1.8)")

            # Direct Open-Meteo root-zone soil moisture check (only when climatic balance is also negative)
            if env.soil_moisture_root is not None and adj_wb_60 < -1.0:
                if env.soil_moisture_root < 0.11:
                    d_score += 2.0
                    factors.append(
                        f"Very Low Root-Zone Soil Moisture ({env.soil_moisture_root:.2f} m³/m³) (+2.0)"
                    )
                elif env.soil_moisture_root < 0.15:
                    d_score += 1.0
                    factors.append(
                        f"Low Root-Zone Soil Moisture ({env.soil_moisture_root:.2f} m³/m³) (+1.0)"
                    )

            # Small / newly established trees (DBH < 5") have restricted root volumes
            if tree.dbh_inches < 5.0 and adj_wb_30 < -1.0:
                d_score += 1.0
                factors.append(f"Small Root Volume (DBH {tree.dbh_inches:.0f}\") amplifies acute drought (+1.0)")

            # Acute Saturation / Root Hypoxia Risk
            wet_sens = max(0.5, 1.45 - 0.22 * wet_tol)
            if adj_wb_60 >= 5.5 or (env.soil_moisture_root is not None and env.soil_moisture_root >= 0.39):
                sat_score = 4.5 * wet_sens
                factors.append(
                    f"Root-Zone Saturation / Hypoxia Pressure (60d P-ET₀={adj_wb_60:+.2f}\""
                    + (f", SM={env.soil_moisture_root:.2f}" if env.soil_moisture_root else "")
                    + f") (Sat={sat_score:.1f})"
                )
            elif adj_wb_60 >= 3.0 or (env.soil_moisture_root is not None and env.soil_moisture_root >= 0.35):
                sat_score = 2.5 * wet_sens
                factors.append(f"Elevated Soil Moisture / Wet Root Zone (60d P-ET₀={adj_wb_60:+.2f}\")")

            if env.soil and "poorly" in (env.soil.drainage_class or "").lower() and sat_score > 0:
                sat_score *= 1.35
                factors.append(f"Poor Drainage ({env.soil.drainage_class}) intensifies hypoxia")

        # Existing fine-root loss amplifies any current acute stress
        if root_reserve_pct < 85.0 and (d_score > 2.0 or sat_score > 2.0):
            amp = 1.0 + 0.6 * ((100.0 - root_reserve_pct) / 100.0)
            d_score *= amp
            sat_score *= amp
            factors.append(
                f"Prior Fine-Root Loss ({root_reserve_pct:.0f}% reserve) amplifies current stress (×{amp:.2f})"
            )

        return min(10.0, d_score), min(10.0, sat_score), factors

    def _calc_soil_risk(
        self, env: EnvironmentalData, traits: Dict, site_ctx: Dict
    ) -> Tuple[float, List[str]]:
        score = 0.0
        factors: List[str] = []

        if not env.soil or env.soil.map_unit_name == "Unknown Soil Type":
            return 0.0, ["Soil Survey: unavailable for these coordinates"]

        if env.soil.sand_pct > 80:
            score += 2.5
            factors.append(f"Excessively Sandy Soil ({env.soil.sand_pct}% sand) (+2.5)")
        elif env.soil.sand_pct > 65:
            score += 1.2
            factors.append(f"High Sand Content ({env.soil.sand_pct}% sand) (+1.2)")

        if 0 < env.soil.aws_0_100 < 6.0:
            score += 3.2
            factors.append(f"Critical Soil Water Storage (AWS={env.soil.aws_0_100} cm) (+3.2)")
        elif 0 < env.soil.aws_0_100 < 10.0:
            score += 2.0
            factors.append(f"Low Soil Water Storage (AWS={env.soil.aws_0_100} cm) (+2.0)")
        elif 0 < env.soil.aws_0_100 < 14.0:
            score += 0.8
            factors.append(f"Moderate Soil Water Storage (AWS={env.soil.aws_0_100} cm) (+0.8)")

        eff_depth = env.soil.restrictive_depth_cm or env.soil.depth_cm
        if 0 < eff_depth < 50.0:
            score += 2.5
            factors.append(
                f"Shallow Root-Restrictive Depth ({eff_depth:.0f} cm"
                + (f": {env.soil.restrictive_layer}" if env.soil.restrictive_layer else "")
                + ") (+2.5)"
            )
        elif 0 < eff_depth < 80.0:
            score += 1.2
            factors.append(f"Moderate Restrictive Layer Depth ({eff_depth:.0f} cm) (+1.2)")

        dc = (env.soil.drainage_class or "").lower()
        wet_tol = float(traits.get("waterlogging_tol", 1.8))
        if "poorly" in dc and wet_tol < 2.5:
            score += 2.2
            factors.append(
                f"Drainage Mismatch: {env.soil.drainage_class} soil for low-waterlogging-tolerance species (+2.2)"
            )
        elif "excessively" in dc and float(traits.get("drought_tol", 2.8)) < 2.5:
            score += 1.8
            factors.append(
                f"Drainage Mismatch: {env.soil.drainage_class} soil for drought-sensitive species (+1.8)"
            )

        if site_ctx.get("topo_position") == "ridge":
            score += 0.6
        elif site_ctx.get("topo_position") == "depression" and wet_tol < 2.5:
            score += 1.0

        return min(10.0, score), factors

    def _calc_structural_risk(
        self,
        tree: Tree,
        env: EnvironmentalData,
        traits: Dict,
        site_ctx: Dict,
        root_reserve_pct: float,
    ) -> Tuple[float, List[str]]:
        base = (6 - tree.condition_score) * 1.4
        factors = [f"Tree Condition {tree.condition_score}/5 (Base {base:.1f})"]

        # Critical Root Zone (CRZ) estimate: ~1.25 ft radius per inch DBH
        crz_ft = max(6.0, tree.dbh_inches * 1.25)
        canopy_r_ft = max(4.0, tree.canopy_spread_feet / 2.0)

        # Wind load scaled by LiDAR/canopy exposure
        wind_mult = float(site_ctx["wind_multiplier"])
        eff_wind = env.wind_speed * wind_mult
        if eff_wind > 40:
            base += 2.5
            factors.append(f"Extreme Effective Wind Load ({eff_wind:.0f} mph) (+2.5)")
        elif eff_wind > 22:
            base += 1.0
            factors.append(f"Elevated Effective Wind Load ({eff_wind:.0f} mph) (+1.0)")

        # Rootzone disturbance weighted by tree maturity (larger CRZ = harder to recover from severance)
        if tree.context_factors.rootzone_disturbance > 0:
            maturity_mult = 1.25 if tree.dbh_inches >= 20 else 1.0
            val = round(tree.context_factors.rootzone_disturbance * 1.15 * maturity_mult, 1)
            base += val
            factors.append(
                f"CRZ Disturbance (CRZ≈{crz_ft:.0f} ft radius, dripline≈{canopy_r_ft:.0f} ft) (+{val})"
            )

        if tree.context_factors.proximity_to_structure > 0:
            val = round(tree.context_factors.proximity_to_structure * 0.6, 1)
            base += val
            factors.append(f"Structure / Target Proximity (+{val})")

        # Roadway proximity: root restriction + species-specific de-icing salt sensitivity!
        if tree.context_factors.proximity_to_roadway > 0:
            salt_tol = float(traits.get("salt_tol", 2.5))
            salt_mult = 1.45 if salt_tol <= 1.8 else (1.0 if salt_tol <= 3.0 else 0.65)
            val = round(tree.context_factors.proximity_to_roadway * 0.65 * salt_mult, 1)
            base += val
            factors.append(
                f"Roadway / De-icing Salt Stress (salt tol {salt_tol:.1f}/5) (+{val})"
            )

        # Chronic fine-root loss + large height increases windthrow / decay risk
        if root_reserve_pct < 65.0 and tree.height_feet >= 50:
            base += 0.8
            factors.append("Tall canopy + depleted root reserve elevates windthrow/root-rot concern (+0.8)")

        return min(10.0, base), factors

    def _calc_pest_risk(
        self,
        tree: Tree,
        traits: Dict,
        effective_root_stress: float,
        chronic_debt_score: float,
    ) -> Tuple[float, str, List[str]]:
        factors: List[str] = []
        found_pests: List[str] = list(traits.get("pests", []))
        lvl = traits.get("endemic_pest_level", "Moderate")

        # Also check legacy pest_matrix by genus OR common_name
        q = tree.species.lower()
        for entry in self.pest_db:
            if (
                entry.get("species", "").lower() in q
                or entry.get("common_name", "").lower() in q
            ):
                for p in entry.get("pests", []):
                    if p not in found_pests:
                        found_pests.append(p)
                if entry.get("risk_level") == "Critical":
                    lvl = "Critical"

        score_map = {"Critical": 7.0, "High": 5.2, "Moderate": 3.2, "Low": 1.5}
        base = score_map.get(lvl, 3.0)
        factors.append(f"Host Endemic Pest Pressure: {lvl} ({base:.1f})")

        if found_pests:
            analysis = f"Key CT host pests/pathogens: {', '.join(found_pests[:6])}."
        else:
            analysis = "General landscape host — monitor seasonal CT pest dashboard."

        # Root/drought stress invites secondary borers, Armillaria, Hypoxylon, Diplodia
        if effective_root_stress >= 6.0 or chronic_debt_score >= 4.0:
            mult = 1.25 if effective_root_stress >= 7.5 else 1.15
            base *= mult
            analysis += " Secondary borer & root-rot susceptibility elevated by root stress."
            factors.append(f"Root-Stress Opportunistic Pest Amplifier (×{mult:.2f})")

        return min(10.0, base), analysis, factors

    def _generate_recommendations(
        self,
        level: str,
        eff_root: float,
        acute_drought: float,
        acute_sat: float,
        chronic_debt: float,
        struct_score: float,
        pest_score: float,
        site_ctx: Dict,
    ) -> str:
        recs: List[str] = []
        if acute_drought >= 5.0:
            recs.append("Provide slow, deep supplemental irrigation across the Critical Root Zone and maintain 2–4\" woodchip mulch (off trunk flare).")
        if acute_sat >= 4.5:
            recs.append("Avoid extra irrigation; inspect root flare for Phytophthora/Armillaria and evaluate soil drainage/aeration.")
        if chronic_debt >= 3.5 and acute_drought < 5.0:
            recs.append("Recent weather is mild, but multi-year root reserve is depleted — prioritize root-zone conservation (mulch, no trenching, low-nitrogen organic soil care) over the next 2–3 growing seasons.")
        if float(site_ctx.get("chronic_light_penalty", 0)) >= 1.5:
            recs.append("Evaluate selective canopy thinning of competing neighbors to improve solar exposure.")
        if struct_score >= 5.5:
            recs.append("Perform Level 2 arborist structural & root-collar inspection.")
        if pest_score >= 5.5:
            recs.append("Check CT Pest Dashboard for active treatment windows on host-specific pests.")
        if level == "Critical":
            recs.append("URGENT: Prioritize ISA Certified Arborist field evaluation.")
        return " ".join(recs) if recs else "Continue routine seasonal monitoring and standard mulch/watering care."

    def search_pests(self, query: str) -> list[dict]:
        query = query.lower().strip()
        results = []
        for entry in self.tree_traits:
            if query in entry.get("species", "").lower() or query in entry.get("common_name", "").lower():
                results.append(
                    {
                        "source": "CT Tree Traits",
                        "match": f"{entry['common_name']} ({entry['species']})",
                        "details": f"Endemic Pest Risk: {entry.get('endemic_pest_level', 'Unknown')}",
                        "pests": entry.get("pests", []),
                    }
                )
        for entry in self.pest_lib:
            title = entry.get("title", "")
            host = entry.get("estimated_host", "")
            if query in title.lower() or (host and query in host.lower()):
                results.append(
                    {
                        "source": "Fact Sheet Library",
                        "match": title,
                        "details": f"Category: {entry.get('category', 'General')}",
                        "url": entry.get("url", ""),
                    }
                )
        return results
