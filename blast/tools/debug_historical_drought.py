import sys
import os
import logging
from datetime import datetime

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from src.weather_service import WeatherService
from src.risk_engine import RiskEngine
from src.data_models import Tree, Location, ContextFactors

def debug_drought(target_date):
    print(f"--- Debugging Drought Logic for {target_date} ---")
    
    # 1. Fetch Weather
    ws = WeatherService()
    lat, lon = 41.38, -72.90 # Hamden, CT
    
    print(f"Fetching weather for {lat}, {lon}...")
    env = ws.fetch_weather(lat, lon, target_date=target_date)
    
    print("\n[Environmental Data]")
    print(f"  > Recent Precip (Last 14 days sum): {env.recent_precipitation} inches")
    print(f"  > Temp: {env.temperature} F")
    print(f"  > Forecast Desc: {env.forecast_description}")
    
    # 2. Setup Dummy Tree (Sensitive Species - Sugar Maple)
    print("\n--- Test Case 1: Sugar Maple (Sensitive) ---")
    tree_maple = Tree(
        species="Acer saccharum", # Sugar Maple (Low Tolerance)
        dbh_inches=20,
        height_feet=50,
        canopy_spread_feet=30,
        condition_score=3, 
        location=Location(lat, lon),
        context_factors=ContextFactors(0,0,0,"")
    )
    
    re = RiskEngine()
    drought_score_maple, factors_maple = re._calc_drought_risk(tree_maple, env)
    print(f"  > Drought Score: {drought_score_maple}")
    print(f"  > Factors: {factors_maple}")

    # 3. Setup Dummy Tree (Tolerant Species - Bur Oak)
    print("\n--- Test Case 2: Bur Oak (Tolerant) ---")
    tree_oak = Tree(
        species="Quercus macrocarpa", # Bur Oak (High Tolerance)
        dbh_inches=20,
        height_feet=50,
        canopy_spread_feet=30,
        condition_score=3,
        location=Location(lat, lon),
        context_factors=ContextFactors(0,0,0,"")
    )

    drought_score_oak, factors_oak = re._calc_drought_risk(tree_oak, env)
    print(f"  > Drought Score: {drought_score_oak}")
    print(f"  > Factors: {factors_oak}")

if __name__ == "__main__":
    # Use user's date or default to a known drought date
    date = "2022-07-15"
    if len(sys.argv) > 1:
        date = sys.argv[1]
    debug_drought(date)
