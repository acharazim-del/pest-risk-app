import sys
import os
import re
from pathlib import Path

# Fix path ensuring src is in pythonpath
sys.path.append(str(Path(__file__).parent.parent))

from src.risk_engine import RiskEngine
from src.weather_service import WeatherService
from src.data_models import Tree, Location, ContextFactors
from src.report_generator import ReportGenerator
from src.model_registry import ModelRegistry

def main():
    print("Initializing B.L.A.S.T. System...")
    engine = RiskEngine()
    weather_service = WeatherService()
    report_gen = ReportGenerator()
    registry = ModelRegistry()
    
    print("\n--- B.L.A.S.T. Risk Assessment Protocol ---")
    
    while True:
        print("\nOptions:")
        print("1. Assess Tree Risk (Standard)")
        print("2. Search Pest Database")
        print("3. Pest Risk Models (Advanced)")
        print("4. Exit")
        
        choice = input("Select an option: ")
        
        if choice == "1":
            run_tree_risk(engine, weather_service, report_gen)
            
        elif choice == "2":
            query = input("Enter host plant name (e.g., 'Oak', 'Maple'): ")
            results = engine.search_pests(query)
            if results:
                print(f"\nFound {len(results)} pests for '{query}':")
                for pest in results:
                    print(f"- {pest}")
            else:
                print(f"No pests found for '{query}'.")

        elif choice == "3":
            run_advanced_models(registry, weather_service)
            
        elif choice == "4":
            print("Exiting...")
            break
        else:
            print("Invalid option.")

def run_advanced_models(registry, weather_service):
    while True:
        print("\n--- Advanced Pest Risk Models ---")
        print("1. Run Models for Location")
        print("2. View Latest Results")
        print("3. Configure Enabled Models")
        print("4. Back to Main Menu")
        
        sub_choice = input("Select an option: ")
        
        if sub_choice == "1":
            try:
                lat_in = input("Enter Latitude (default 41.4): ")
                lat = float(lat_in) if lat_in else 41.4
                lon_in = input("Enter Longitude (default -72.9): ")
                lon = float(lon_in) if lon_in else -72.9
                
                # Fetch weather
                print("Fetching weather and determining station...")
                env_data = weather_service.fetch_weather(lat, lon)
                print(f"Weather data updated. {env_data.forecast_description}")
                
                station = weather_service.find_closest_station(lat, lon)
                station_id = station['id'] if station else None
                
                # Update GDD
                from src.gdd import update_daily_gdd
                print("Updating GDD calculations...")
                update_daily_gdd(station_id)
                
                # Run Models
                print("Running pest risk models...")
                count = registry.run_enabled_models(station_id)
                print(f"Executed {count} models.")
                
                # Auto-show results
                results = registry.get_results()
                if results:
                    print("\n--- Risk Assessment Results ---")
                    for res in results:
                        risk_str = "HIGH" if res['risk_level'] == 3 else "MODERATE" if res['risk_level'] == 2 else "LOW"
                        print(f"[{risk_str}] {res['pest_name']}: {res['reason']}")
            except ValueError:
                print("Invalid input.")
            except Exception as e:
                print(f"Error: {e}")
            
        elif sub_choice == "2":
            results = registry.get_results()
            if not results:
                print("No results found.")
            else:
                print("\n--- Latest Risk Assessment Results ---")
                for res in results:
                    risk_str = "HIGH" if res['risk_level'] == 3 else "MODERATE" if res['risk_level'] == 2 else "LOW"
                    print(f"[{risk_str}] {res['pest_name']}: {res['reason']}")

        elif sub_choice == "3":
            enabled = registry.get_enabled_models()
            all_models = list(registry.models.keys())
            
            print("\nEnabled Models:")
            for i, name in enumerate(all_models, 1):
                status = "[x]" if name in enabled else "[ ]"
                print(f"{i}. {status} {name}")
                
            print("\nEnter number to toggle, or 'done' to return.")
            while True:
                toggle = input("Toggle > ")
                if toggle.lower() == 'done':
                    break
                try:
                    idx = int(toggle) - 1
                    if 0 <= idx < len(all_models):
                        name = all_models[idx]
                        if name in enabled:
                            enabled.remove(name)
                        else:
                            enabled.append(name)
                        registry.set_enabled_models(enabled)
                        print(f"Toggled {name}.")
                    else:
                        print("Invalid number.")
                except ValueError:
                    print("Invalid input.")
                    
        elif sub_choice == "4":
            break

def run_tree_risk(engine, weather_service, report_gen):
    try:
        species = input("Enter Tree Species (e.g., White Oak): ")
        dbh_in = input("Enter DBH (inches): ")
        dbh = float(dbh_in) if dbh_in else 10.0
        
        height_in = input("Enter Height (feet): ")
        height = float(height_in) if height_in else 30.0
        
        spread_in = input("Enter Canopy Spread (feet): ")
        spread = float(spread_in) if spread_in else 20.0
        
        cond_in = input("Enter Condition (1-5, 5 is best): ")
        condition = int(cond_in) if cond_in else 5
        
        lat_in = input("Enter Latitude: ")
        lat = float(lat_in) if lat_in else 41.4
        
        lon_in = input("Enter Longitude: ")
        lon = float(lon_in) if lon_in else -72.9
        
        print("\n--- Context Factors (0=None, 1=Mild, 2=Mod, 3=Extreme) ---")
        try:
            road = int(input("Proximity to Roadway (0-3): ") or 0)
            struct = int(input("Proximity to Structure (0-3): ") or 0)
            roots = int(input("Root Disturbance (0-3): ") or 0)
        except ValueError:
            print("Invalid input for context factors. Defaulting to 0.")
            road, struct, roots = 0, 0, 0
        
        # Build Objects
        loc = Location(lat, lon)
        ctx = ContextFactors(road, struct, roots)
        tree = Tree(species, dbh, height, spread, condition, loc, ctx)
        
        # 1. Fetch Weather
        print("\nFetching Weather Data...")
        env_data = weather_service.fetch_weather(lat, lon)
        print(f"Weather Fetched: Temp {env_data.temperature}F, Wind {env_data.wind_speed}mph")
        print(f"Forecast: {env_data.forecast_short_term}")
        
        # 1b. Fetch Soil Data (New Phase 3C)
        from src.soil_service import SoilService
        print("Fetching Soil Data...")
        soil_service = SoilService()
        soil_data = soil_service.fetch_soil_data(lat, lon)
        env_data.soil = soil_data
        
        if soil_data:
            print(f"Soil Map Unit: {soil_data.map_unit_name}")
            print(f"USDA Web Soil Survey: {soil_data.usda_url}")
            print(f"UC Davis SoilWeb: {soil_data.soilweb_url}")
        
        # 2. Calculate Risk
        print("Calculating Risk...")
        risk = engine.calculate_risk(tree, env_data)
        
        # 3. Print Report
        print("\n" + "="*40)
        print(f"RISK ASSESSMENT REPORT: {tree.species}")
        print("="*40)
        print(f"Aggregated Risk: {risk.aggregated_risk_score}/10 [{risk.risk_level.upper()}]")
        print(f"Recommendations: {risk.recommendations}")
        
        # 4. Generate HTML
        html_content = report_gen.generate_html(tree, env_data, risk)
        
        # SECURITY: Sanitize filename to prevent path traversal. Only allow letters,
        # numbers, underscores, and hyphens. See docs/SECURITY_POLICY.md.
        # Do not change without explicit user consent.
        safe_name = re.sub(r'[^a-zA-Z0-9_-]', '_', tree.species)
        filename = f"RiskReport_{safe_name}.html"
        with open(filename, "w") as f:
            f.write(html_content)
            
        print(f"\n[SUCCESS] HTML Report saved to: {filename}")
        print("="*40)

    except ValueError as e:
        print(f"Input Error: {e}")
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    main()
