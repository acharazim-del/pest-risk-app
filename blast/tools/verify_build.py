import sys
import os

# Ensure src is in path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from src.data_models import Tree, Location, ContextFactors
from src.weather_service import WeatherService
from src.risk_engine import RiskEngine

def verify():
    print("--- Verifying Build ---")
    
    # Mock Input
    loc = Location(40.7128, -74.0060)
    # Context: Road=1(Mild), Structure=0(None), Roots=2(Moderate)
    ctx = ContextFactors(proximity_to_roadway=1, proximity_to_structure=0, rootzone_disturbance=2, notes="Test Run")
    tree = Tree("White Oak", 24.5, 60, 45, 3, loc, ctx) # Condition 3/5
    
    print(f"Tree: {tree.species}, Condition: {tree.condition_score}")
    
    # Weather
    print("Fetching Weather...")
    ws = WeatherService()
    try:
        env = ws.fetch_weather(loc.latitude, loc.longitude)
        print(f"Weather: {env.temperature}F, {env.forecast_short_term}")
    except Exception as e:
        print(f"Weather Failed: {e}")
        return

    # Risk
    print("Calculating Risk...")
    re = RiskEngine()
    risk = re.calculate_risk(tree, env)
    
    # Report
    print("\n--- REPORT ---")
    print(f"Drought: {risk.drought_susceptibility}")
    print(f"Structure: {risk.structural_risk}")
    print(f"Pest: {risk.pest_risk_score} ({risk.pest_risk_analysis})")
    print(f"Total: {risk.aggregated_risk_score} [{risk.risk_level}]")
    print(f"Recs: {risk.recommendations}")
    
    # HTML Gen
    print("\nGenerating HTML...")
    from src.report_generator import ReportGenerator
    rg = ReportGenerator()
    html = rg.generate_html(tree, env, risk)
    
    filename = "test_report.html"
    with open(filename, "w") as f:
        f.write(html)
    
    if os.path.exists(filename) and os.path.getsize(filename) > 0:
        print(f"[SUCCESS] HTML generated: {filename} ({os.path.getsize(filename)} bytes)")
    else:
        print("[FAILURE] HTML file not created or empty.")

    print("--- Verification Complete ---")

if __name__ == "__main__":
    verify()
