import json
import logging
import os
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_from_directory

# Allow running both as `python -m src.app` and directly
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.alert_monitor import get_regional_pest_context
from src.data_models import ContextFactors, Location, Tree
from src.forecast_service import ForecastService
from src.gdd import get_cumulative_gdd
from src.lidar_context import fetch_ct_eco_lidar_profile
from src.property_store import (
    SAFE_FILENAME_RE,
    UPLOAD_DIR,
    add_pin_photo,
    create_pin,
    delete_pin,
    get_pin,
    list_pins,
    save_pin_assessment,
    update_pin,
)
from src.pest_models.diseases import (
    brown_patch_risk,
    dollar_spot_risk,
    powdery_mildew_risk,
    red_thread_risk,
    summer_patch_risk,
)
from src.pest_models.insects import (
    armyworm_risk,
    ataenius_risk,
    bagworm_risk,
    chinch_bug_risk,
    cottony_maple_leaf_scale_risk,
    cutworm_risk,
    generic_pest_risk,
    hemlock_woolly_adelgid_risk,
    mosquito_risk,
    spongy_moth_risk,
    spruce_spider_mite_risk,
    tick_risk,
    white_grub_risk,
    winter_moth_risk,
)
from src.pest_models.ornamental_diseases import (
    apple_scab_risk,
    beech_bark_disease_risk,
    beech_leaf_disease_risk,
    boxwood_blight_risk,
    brown_rot_risk,
    cedar_apple_rust_risk,
    dogwood_anthracnose_risk,
)
from src.risk_engine import RiskEngine
from src.soil_service import SoilService
from src.weather_service import WeatherService

logger = logging.getLogger(__name__)
app = Flask(__name__)

# Initialize Services
risk_engine = RiskEngine()
weather_service = WeatherService()
soil_service = SoilService()
forecast_service = ForecastService()

REGISTRY_PATH = Path(__file__).parent.parent / "data" / "pest_registry.json"

RISK_FUNCTIONS = {
    # Insects & Vectors
    "cutworm": cutworm_risk,
    "armyworm": armyworm_risk,
    "ataenius": ataenius_risk,
    "white_grub": white_grub_risk,
    "chinch_bug": chinch_bug_risk,
    "winter_moth": winter_moth_risk,
    "bagworm": bagworm_risk,
    "spongy_moth": spongy_moth_risk,
    "cottony_maple_leaf_scale": cottony_maple_leaf_scale_risk,
    "hemlock_woolly_adelgid": hemlock_woolly_adelgid_risk,
    "spruce_spider_mite": spruce_spider_mite_risk,
    "tick": tick_risk,
    "mosquito": mosquito_risk,
    # Turf Diseases
    "dollar_spot": dollar_spot_risk,
    "brown_patch": brown_patch_risk,
    "red_thread": red_thread_risk,
    "summer_patch": summer_patch_risk,
    # Ornamental & Tree Diseases / Nematodes
    "apple_scab": apple_scab_risk,
    "dogwood_anthracnose": dogwood_anthracnose_risk,
    "cedar_apple_rust": cedar_apple_rust_risk,
    "brown_rot": brown_rot_risk,
    "boxwood_blight": boxwood_blight_risk,
    "powdery_mildew": powdery_mildew_risk,
    "beech_leaf_disease": beech_leaf_disease_risk,
    "beech_bark_disease": beech_bark_disease_risk,
}


def _optional_float(val):
    if val is None or val == "":
        return None
    return float(val)


@app.route("/")
def home():
    return render_template("wizard.html")


@app.route("/pest-dashboard")
def pest_dashboard():
    return render_template("pest_dashboard.html")


@app.route("/property-map")
def property_map():
    return render_template("property_map.html")


@app.route("/api/lidar/sample", methods=["GET"])
def sample_lidar():
    """Live ~1s CT ECO 2023 LiDAR sample (tree height, neighbor canopy, TPI, horizon sun est)."""
    try:
        lat = float(request.args["lat"])
        lon = float(request.args["lon"])
        profile = fetch_ct_eco_lidar_profile(lat, lon)
        return jsonify(profile)
    except (KeyError, ValueError):
        return jsonify({"error": "Valid lat and lon query parameters are required."}), 400
    except Exception:
        logger.exception("Error in /api/lidar/sample")
        return jsonify({"error": "Unable to sample CT ECO LiDAR."}), 500


@app.route("/api/pins", methods=["GET"])
def api_list_pins():
    return jsonify({"pins": list_pins()})


@app.route("/api/pins", methods=["POST"])
def api_create_pin():
    try:
        payload = request.json or {}
        if "lat" not in payload or "lon" not in payload:
            return jsonify({"error": "lat and lon are required."}), 400
        pin = create_pin(payload)
        return jsonify({"pin": pin}), 201
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid pin data."}), 400
    except Exception:
        logger.exception("Error creating pin")
        return jsonify({"error": "Unable to create pin."}), 500


@app.route("/api/pins/<int:pin_id>", methods=["PUT"])
def api_update_pin(pin_id: int):
    try:
        payload = request.json or {}
        pin = update_pin(pin_id, payload)
        if not pin:
            return jsonify({"error": "Pin not found."}), 404
        return jsonify({"pin": pin})
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid pin update."}), 400
    except Exception:
        logger.exception("Error updating pin %s", pin_id)
        return jsonify({"error": "Unable to update pin."}), 500


@app.route("/api/pins/<int:pin_id>", methods=["DELETE"])
def api_delete_pin(pin_id: int):
    if not delete_pin(pin_id):
        return jsonify({"error": "Pin not found."}), 404
    return jsonify({"success": True})


@app.route("/api/pins/<int:pin_id>/photos", methods=["POST"])
def api_upload_pin_photo(pin_id: int):
    pin = get_pin(pin_id)
    if not pin:
        return jsonify({"error": "Pin not found."}), 404
    if "file" not in request.files:
        return jsonify({"error": "No photo file provided."}), 400
    f = request.files["file"]
    photo_type = request.form.get("photo_type", "general")
    caption = request.form.get("caption", "")
    try:
        photo = add_pin_photo(
            pin_id,
            f.read(),
            original_name=f.filename or "",
            photo_type=photo_type,
            caption=caption,
        )
        updated_pin = get_pin(pin_id)
        # Compare sky_view photo against 2023 LiDAR open_sky_pct if both exist
        comparison = None
        if photo.get("sky_open_pct") is not None and updated_pin and updated_pin.get("lidar_profile"):
            lidar_sky = updated_pin["lidar_profile"].get("open_sky_pct_est")
            if lidar_sky is not None:
                diff = round(photo["sky_open_pct"] - float(lidar_sky), 1)
                if diff >= 15.0:
                    verdict = "More open sky than 2023 LiDAR (likely tree removal / crown thinning since 2023)"
                elif diff <= -15.0:
                    verdict = "More shaded than 2023 LiDAR (leaf-on canopy closure or new growth since 2023)"
                else:
                    verdict = "Closely matches 2023 LiDAR horizon"
                comparison = {
                    "photo_open_sky_pct": photo["sky_open_pct"],
                    "lidar_2023_open_sky_pct": lidar_sky,
                    "delta_pct": diff,
                    "verdict": verdict,
                    "note": "Uncalibrated sky-fraction estimate from upward photo.",
                }
        return jsonify({"photo": photo, "pin": updated_pin, "sky_comparison": comparison}), 201
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception:
        logger.exception("Error uploading photo for pin %s", pin_id)
        return jsonify({"error": "Unable to process photo upload."}), 500


@app.route("/api/uploads/<filename>", methods=["GET"])
def api_serve_upload(filename: str):
    # SECURITY: strict regex prevents path traversal
    if not SAFE_FILENAME_RE.match(filename):
        return jsonify({"error": "Invalid filename."}), 400
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/api/pins/<int:pin_id>/assess", methods=["POST"])
def api_assess_pin(pin_id: int):
    pin = get_pin(pin_id)
    if not pin:
        return jsonify({"error": "Pin not found."}), 404
    try:
        req = request.json or {}
        target_date = req.get("date") or None

        # Fold post-2023 site delta overrides directly into root disturbance & notes
        eff_roots = int(pin["roots"])
        extra_notes = []
        delta_type = pin.get("delta_type", "none")
        if delta_type == "grade_fill":
            eff_roots = max(eff_roots, 3)
            extra_notes.append("POST-2023 DELTA: Grade fill over root zone (high root suffocation/hypoxia risk)")
        elif delta_type == "grade_cut":
            eff_roots = max(eff_roots, 2)
            extra_notes.append("POST-2023 DELTA: Grade cut / root severance near CRZ")
        elif delta_type == "removed_tree":
            extra_notes.append("POST-2023 DELTA: Tree/canopy removed since 2023 LiDAR flight")
        elif delta_type == "added_tree":
            extra_notes.append("POST-2023 DELTA: Newly planted since 2023 LiDAR (restricted establishment root volume)")
        elif delta_type == "crown_pruned":
            extra_notes.append("POST-2023 DELTA: Crown pruned/raised since 2023 LiDAR")
        if pin.get("delta_notes"):
            extra_notes.append(f"Field delta note: {pin['delta_notes']}")

        ctx = ContextFactors(
            proximity_to_roadway=int(pin["roadway"]),
            proximity_to_structure=int(pin["structure"]),
            rootzone_disturbance=eff_roots,
            notes=" | ".join(filter(None, [pin.get("notes", ""), *extra_notes])),
            sun_exposure=pin.get("sun_exposure", "unknown"),
            canopy_position=pin.get("canopy_position", "unknown"),
            topo_position=pin.get("topo_position", "unknown"),
            lidar_sun_hours_season=pin.get("lidar_sun_hours_season"),
            lidar_open_sky_pct=pin.get("lidar_open_sky_pct"),
            lidar_tree_height_ft=pin.get("lidar_tree_height_ft"),
            lidar_neighbor_max_ft=pin.get("lidar_neighbor_max_ft"),
            lidar_tpi_m=pin.get("lidar_tpi_m"),
        )
        tree = Tree(
            species=pin["species"],
            dbh_inches=float(pin["dbh"]),
            height_feet=float(pin["height"]),
            canopy_spread_feet=float(pin["spread"]),
            condition_score=int(pin["condition"]),
            location=Location(float(pin["lat"]), float(pin["lon"])),
            context_factors=ctx,
        )

        env_data = weather_service.fetch_weather(tree.location.latitude, tree.location.longitude, target_date)
        soil_data = soil_service.fetch_soil_data(tree.location.latitude, tree.location.longitude)
        env_data.soil = soil_data
        assessment = risk_engine.calculate_risk(tree, env_data)

        # Prepend post-2023 delta notes into risk factors so they're prominent
        for note in reversed(extra_notes):
            assessment.risk_factors.insert(0, note)

        result_payload = {
            "assessment": asdict(assessment),
            "soil": asdict(soil_data) if soil_data else None,
            "weather": {
                "temp": env_data.temperature,
                "precip": env_data.recent_precipitation,
                "et0_60d": env_data.et0_60d,
                "water_balance_60d": env_data.water_balance_60d,
                "soil_moisture_root": env_data.soil_moisture_root,
                "wind": env_data.wind_speed,
            },
        }
        save_pin_assessment(pin_id, result_payload)
        return jsonify({**result_payload, "pin": get_pin(pin_id)})
    except Exception:
        logger.exception("Error assessing pin %s", pin_id)
        return jsonify({"error": "Unable to assess property pin."}), 500


@app.route("/api/assess", methods=["POST"])
def assess_risk():
    data = request.json or {}
    try:
        loc = Location(float(data["lat"]), float(data["lon"]))
        ctx = ContextFactors(
            proximity_to_roadway=int(data.get("roadway", 0)),
            proximity_to_structure=int(data.get("structure", 0)),
            rootzone_disturbance=int(data.get("roots", 0)),
            notes=str(data.get("notes", "")),
            sun_exposure=str(data.get("sun_exposure", "unknown")),
            canopy_position=str(data.get("canopy_position", "unknown")),
            topo_position=str(data.get("topo_position", "unknown")),
            lidar_sun_hours_season=_optional_float(data.get("lidar_sun_hours_season")),
            lidar_open_sky_pct=_optional_float(data.get("lidar_open_sky_pct")),
            lidar_tree_height_ft=_optional_float(data.get("lidar_tree_height_ft")),
            lidar_neighbor_max_ft=_optional_float(data.get("lidar_neighbor_max_ft")),
            lidar_tpi_m=_optional_float(data.get("lidar_tpi_m")),
        )

        tree = Tree(
            species=str(data["species"]),
            dbh_inches=float(data["dbh"]),
            height_feet=float(data["height"]),
            canopy_spread_feet=float(data["spread"]),
            condition_score=int(data["condition"]),
            location=loc,
            context_factors=ctx,
        )

        target_date = data.get("date") or None

        env_data = weather_service.fetch_weather(loc.latitude, loc.longitude, target_date)
        soil_data = soil_service.fetch_soil_data(loc.latitude, loc.longitude)
        env_data.soil = soil_data

        assessment = risk_engine.calculate_risk(tree, env_data)

        return jsonify(
            {
                "assessment": assessment.__dict__,
                "soil": soil_data.__dict__ if soil_data else None,
                "weather": {
                    "temp": env_data.temperature,
                    "precip": env_data.recent_precipitation,
                    "precip_30d": env_data.precip_30d,
                    "et0_60d": env_data.et0_60d,
                    "water_balance_60d": env_data.water_balance_60d,
                    "soil_moisture_root": env_data.soil_moisture_root,
                    "soil_temp_2in": env_data.soil_temp_2in,
                    "wind": env_data.wind_speed,
                },
            }
        )
    except (KeyError, ValueError, TypeError) as e:
        logger.warning("Invalid /api/assess request: %s", e)
        return jsonify({"error": "Invalid input parameters."}), 400
    except Exception:
        logger.exception("Error in /api/assess")
        return jsonify({"error": "Internal error computing tree risk assessment."}), 500


@app.route("/api/pest-models", methods=["GET"])
def get_pest_models():
    """Evaluate all registered pest & disease models using a single YTD single-sine GDD + LWD source."""
    try:
        location = request.args.get("location", "06517")
        target_date = request.args.get("date", "").strip()

        zip_to_coords = {
            "06517": (41.38, -72.90),  # Hamden, CT
            "06514": (41.38, -72.90),  # Hamden, CT
            "06106": (41.76, -72.67),  # Hartford, CT
            "06095": (41.85, -72.64),  # Windsor, CT
            "06424": (41.58, -72.50),  # East Hampton, CT
            "06426": (41.35, -72.39),  # Essex, CT
        }

        if "," in location:
            lat, lon = map(float, location.split(","))
        else:
            lat, lon = zip_to_coords.get(location, (41.38, -72.90))

        if target_date:
            datetime.strptime(target_date, "%Y-%m-%d")
        else:
            target_date = datetime.now().strftime("%Y-%m-%d")

        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            registry = json.load(f)

        # Single weather & YTD GDD synchronization into SQLite
        env = weather_service.fetch_weather(lat, lon, target_date=target_date)
        station_id = env.station_id
        ytd_gdd50 = round(get_cumulative_gdd(50, station_id, target_date=target_date), 1)
        ytd_gdd32 = round(get_cumulative_gdd(32, station_id, target_date=target_date), 1)

        include_alerts = request.args.get("alerts", "1") != "0"
        regional_ctx = get_regional_pest_context(
            lat,
            lon,
            station_id=station_id,
            target_date=target_date,
            include_live_feeds=include_alerts,
        )

        for pest in registry["pests"]:
            pest_id = pest["id"]
            gdd_base = pest.get("data_requirements", {}).get("gdd_base")
            display_gdd = None
            if gdd_base in (32, 50, 55):
                display_gdd = (
                    ytd_gdd50
                    if gdd_base == 50
                    else ytd_gdd32
                    if gdd_base == 32
                    else round(
                        get_cumulative_gdd(int(gdd_base), station_id, target_date=target_date),
                        1,
                    )
                )

            try:
                if pest_id in RISK_FUNCTIONS:
                    risk_level, risk_message = RISK_FUNCTIONS[pest_id](
                        station_id=station_id, target_date=target_date
                    )
                elif gdd_base is not None:
                    risk_level, risk_message = generic_pest_risk(
                        pest, station_id=station_id, target_date=target_date
                    )
                else:
                    risk_level, risk_message = 1, "No model handler configured"
            except Exception:
                logger.exception("Model failed for pest_id=%s", pest_id)
                risk_level, risk_message = 0, "Model evaluation error"

            pest["current_assessment"] = {
                "risk": risk_level,
                "message": risk_message,
                "gdd": display_gdd,
                "location": f"{lat}, {lon}",
                "date": target_date,
            }
            if pest_id in regional_ctx:
                pest["regional_context"] = regional_ctx[pest_id]

        return jsonify(registry)
    except ValueError:
        return jsonify({"error": "Invalid location or date format (expected YYYY-MM-DD)."}), 400
    except Exception:
        logger.exception("Error in /api/pest-models")
        return jsonify({"error": "Internal error evaluating pest models."}), 500


@app.route("/api/pest-models", methods=["POST"])
def add_pest_model():
    """Add a new GDD-based pest model with validation."""
    try:
        data = request.json or {}
        required_fields = ["name", "scientific_name", "description", "gdd_base", "data_source"]
        for field in required_fields:
            if field not in data:
                return jsonify({"error": f"Missing required field: {field}"}), 400

        base_int = int(data["gdd_base"])
        if base_int not in (32, 50, 55):
            return jsonify({"error": "gdd_base must be 32, 50, or 55"}), 400

        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            registry = json.load(f)

        pest_id = str(data["name"]).lower().strip().replace(" ", "_")
        if any(p["id"] == pest_id for p in registry["pests"]):
            return jsonify({"error": "Pest model with this name already exists"}), 400

        new_pest = {
            "id": pest_id,
            "name": data["name"],
            "scientific_name": data["scientific_name"],
            "description": data["description"],
            "model_type": "gdd",
            "category": "insect",
            "pest_type": data.get("pest_type", "ornamental"),
            "data_requirements": {
                "temperature": True,
                "gdd_base": base_int,
                "historical_days": 180,
            },
            "thresholds": data.get(
                "thresholds",
                {
                    "low": {"min": 0, "max": 200},
                    "moderate": {"min": 200, "max": 500},
                    "high": {"min": 500, "max": 1000},
                },
            ),
            "data_source": data["data_source"],
            "enabled": True,
            "order": len(registry["pests"]) + 1,
        }

        registry["pests"].append(new_pest)
        with open(REGISTRY_PATH, "w", encoding="utf-8") as f:
            json.dump(registry, f, indent=2)

        return jsonify({"success": True, "pest": new_pest}), 201
    except Exception:
        logger.exception("Error in POST /api/pest-models")
        return jsonify({"error": "Unable to add pest model."}), 500


@app.route("/api/pest-models/<pest_id>", methods=["DELETE"])
def remove_pest_model(pest_id):
    """Remove a pest model."""
    try:
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            registry = json.load(f)

        original_count = len(registry["pests"])
        registry["pests"] = [p for p in registry["pests"] if p["id"] != pest_id]

        if len(registry["pests"]) == original_count:
            return jsonify({"error": "Pest model not found"}), 404

        with open(REGISTRY_PATH, "w", encoding="utf-8") as f:
            json.dump(registry, f, indent=2)

        return jsonify({"success": True}), 200
    except Exception:
        logger.exception("Error deleting pest model %s", pest_id)
        return jsonify({"error": "Unable to remove pest model."}), 500


@app.route("/api/regional-alerts", methods=["GET"])
def get_regional_alerts():
    """Return CT/UMass/CAES/iNaturalist regional surveillance + multi-year biocontrol carryover."""
    try:
        location = request.args.get("location", "06424")
        target_date = request.args.get("date", "").strip() or None
        force_refresh = request.args.get("refresh", "0") == "1"

        zip_to_coords = {
            "06517": (41.38, -72.90),
            "06514": (41.38, -72.90),
            "06106": (41.76, -72.67),
            "06095": (41.85, -72.64),
            "06424": (41.58, -72.50),
            "06426": (41.35, -72.39),
        }
        if "," in location:
            lat, lon = map(float, location.split(","))
        else:
            lat, lon = zip_to_coords.get(location, (41.58, -72.50))

        if target_date:
            datetime.strptime(target_date, "%Y-%m-%d")

        station = weather_service.find_closest_station(lat, lon)
        station_id = station["id"] if station else "unknown_loc"

        ctx = get_regional_pest_context(
            lat,
            lon,
            station_id=station_id,
            target_date=target_date,
            include_live_feeds=True,
            force_refresh=force_refresh,
        )
        return jsonify(
            {
                "location": f"{lat}, {lon}",
                "station_id": station_id,
                "date": target_date or datetime.now().strftime("%Y-%m-%d"),
                "alerts_by_pest": ctx,
            }
        )
    except ValueError:
        return jsonify({"error": "Invalid location or date format."}), 400
    except Exception:
        logger.exception("Error in /api/regional-alerts")
        return jsonify({"error": "Unable to retrieve regional pest alerts."}), 500


@app.route("/api/forecast", methods=["GET"])
def get_forecast():
    """Get 14-day forecast with GDD and Disease Risk."""
    try:
        lat = request.args.get("lat", type=float) or 41.38
        lon = request.args.get("lon", type=float) or -72.90
        data = forecast_service.fetch_forecast(lat, lon)
        return jsonify(data)
    except Exception:
        logger.exception("Error in /api/forecast")
        return jsonify({"error": "Unable to fetch forecast."}), 500


if __name__ == "__main__":
    # SECURITY: debug MUST be False. See docs/SECURITY_POLICY.md Rule 2.
    # SECURITY: host MUST be '127.0.0.1' unless network-level access control (Tailscale) is in place.
    # See docs/SECURITY_POLICY.md Rule 4.
    app.run(debug=False, host="127.0.0.1", port=5000)
