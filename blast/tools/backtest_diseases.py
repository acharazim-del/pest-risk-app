import sys
import os
import argparse
from datetime import datetime

# Add src to pythonpath
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from src.weather_service import WeatherService
from src.model_registry import ModelRegistry
from src.database import get_db

from src.pest_models.diseases import (
    dollar_spot_risk, brown_patch_risk, 
    red_thread_risk, summer_patch_risk
)
from src.pest_models.ornamental_diseases import (
    apple_scab_risk, dogwood_anthracnose_risk, 
    cedar_apple_rust_risk, brown_rot_risk
)

def backtest_diseases(target_date, lat, lon):
    try:
        print(f"\n--- Disease Backtesting Tool ---")
        print(f"Target Date: {target_date}")
        print(f"Location: {lat}, {lon}")
        
        # 1. Fetch Historical Weather
        print("\n1. Fetching Historical Weather Data...")
        ws = WeatherService()
        ws.fetch_weather(lat, lon, target_date=target_date)
        print("   [OK] Weather data successfully fetched.")

        # 2. Run Disease Models
        print("\n2. Running Disease Risk Models...")
        
        # Initialize registry to get station_id context if needed
        station = ws.find_closest_station(lat, lon)
        station_id = station['id'] if station else None
        
        results = [
            ("Dollar Spot", *dollar_spot_risk(station_id, target_date=target_date)),
            ("Brown Patch", *brown_patch_risk(station_id, target_date=target_date)),
            ("Red Thread", *red_thread_risk(station_id, target_date=target_date)),
            ("Summer Patch", *summer_patch_risk(station_id, target_date=target_date)),
            ("Apple Scab", *apple_scab_risk(station_id, target_date=target_date)),
            ("Dogwood Anthracnose", *dogwood_anthracnose_risk(station_id, target_date=target_date)),
            ("Cedar-Apple Rust", *cedar_apple_rust_risk(station_id, target_date=target_date)),
            ("Brown Rot", *brown_rot_risk(station_id, target_date=target_date))
        ]

        # 4. Output Results
        print("\n3. Backtest Results:")
        print("-" * 75)
        print(f"{'DISEASE':<20} | {'RISK LEVEL':<12} | {'REASON'}")
        print("-" * 75)
        
        for name, risk, reason in results:
            risk_labels = {3: "HIGH", 2: "MODERATE", 1: "LOW", 0: "NO DATA"}
            risk_str = risk_labels.get(risk, "UNKNOWN")
            print(f"{name:<20} | {risk_str:<12} | {reason}")
        print("-" * 75)
        
    except Exception as e:
        print(f"\n[ERROR] Prediction Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backtest disease models against historical data.")
    parser.add_argument("date", help="Target date in YYYY-MM-DD format")
    parser.add_argument("--lat", type=float, default=41.38, help="Latitude (default: 41.38 Hamden, CT)")
    parser.add_argument("--lon", type=float, default=-72.90, help="Longitude (default: -72.90 Hamden, CT)")
    
    args = parser.parse_args()
    
    backtest_diseases(args.date, args.lat, args.lon)
