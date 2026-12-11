import sys
import os
from pathlib import Path

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.data_models import Tree, Location, ContextFactors, EnvironmentalData, SoilData
from src.risk_engine import RiskEngine

def test_soil_risk():
    print("Testing Soil Risk Logic...")
    engine = RiskEngine()
    
    # Mock Data
    loc = Location(40.0, -73.0)
    ctx = ContextFactors()
    tree = Tree("Quercus rubra", 20, 40, 30, 5, loc, ctx)
    
    # Impact: High Sand (should be +2)
    soil_sandy = SoilData("Sandy Soil", "url", "url", sand_pct=85.0, aws_0_100=15.0, depth_cm=200.0)
    env_sandy = EnvironmentalData(0.0, 70, 50, 5, soil=soil_sandy)
    
    risk_sandy = engine.calculate_risk(tree, env_sandy)
    print(f"\nSandy Soil Risk Factors: {risk_sandy.risk_factors}")
    
    found_sand = False
    for f in risk_sandy.risk_factors:
        if "Extreme Sand Content" in f:
            found_sand = True
            print("   > SUCCESS: Detected Extreme Sand Risk")
            
    if not found_sand:
        print("   > FAIL: Did not detect Extreme Sand Risk")
        sys.exit(1)

    # Impact: Low Water Storage (should be +3)
    soil_dry = SoilData("Dry Soil", "url", "url", sand_pct=10.0, aws_0_100=4.0, depth_cm=200.0)
    env_dry = EnvironmentalData(0.0, 70, 50, 5, soil=soil_dry)
    
    risk_dry = engine.calculate_risk(tree, env_dry)
    print(f"\nDry Soil Risk Factors: {risk_dry.risk_factors}")
    
    found_dry = False
    for f in risk_dry.risk_factors:
        if "Critical Water Storage" in f:
            found_dry = True
            print("   > SUCCESS: Detected Critical Water Storage Risk")
            
    if not found_dry:
        print("   > FAIL: Did not detect Critical Water Storage Risk")
        sys.exit(1)

    print("\nAll Soil Risk Tests Passed!")

if __name__ == "__main__":
    test_soil_risk()
