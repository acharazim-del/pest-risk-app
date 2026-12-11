import sys
import os
from pathlib import Path

# Fix path ensuring src is in pythonpath
sys.path.append(str(Path(__file__).parent.parent))

from src.risk_engine import RiskEngine
from src.weather_service import WeatherService
from src.soil_service import SoilService
from src.data_models import Tree, Location, ContextFactors
from src.report_generator import ReportGenerator

def verify_soil_integration():
    print("Verifying Soil Data Integration...")
    
    # Hamden, CT
    lat = 41.41
    lon = -72.90
    
    # 1. Fetch Data
    ws = WeatherService()
    env = ws.fetch_weather(lat, lon)
    
    ss = SoilService()
    soil = ss.fetch_soil_data(lat, lon)
    env.soil = soil
    
    print(f"Soil Data Fetched: {soil.map_unit_name}")
    print(f"USDA Link: {soil.usda_url}")
    
    # 2. Create Dummy Tree
    loc = Location(lat, lon)
    ctx = ContextFactors(0, 0, 0)
    tree = Tree("Test Oak", 20.0, 40.0, 30.0, 5, loc, ctx)
    
    # 3. Calc Risk
    re = RiskEngine()
    risk = re.calculate_risk(tree, env)
    
    # 4. Generate Report
    rg = ReportGenerator()
    html = rg.generate_html(tree, env, risk)
    
    # 5. Verify HTML Content
    # Now we expect valid soil names like "Branford" or "silt loam"
    if "Soil Data Available" in html or "silt loam" in html:
        print(f"SUCCESS: Soil data found in HTML report.")
        if "Branford" in html:
            print("   > Precise Soil Name Verified (Hamden Test Case)")
        
        # Save for manual inspection if needed
        with open("val_soil_report.html", "w") as f:
            f.write(html)
    else:
        print("FAIL: Soil section missing from HTML report.")
        sys.exit(1)

if __name__ == "__main__":
    verify_soil_integration()
