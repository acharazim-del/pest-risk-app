import sys
import os
import json

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from src.risk_engine import RiskEngine
from src.data_models import Tree, Location, ContextFactors, EnvironmentalData

def test_match():
    re = RiskEngine()
    print(f"Loaded {len(re.drought_db)} entries from drought_tolerance.json")
    
    species_input = "Sugar Maple"
    print(f"\nTesting Species Input: '{species_input}'")
    
    tree = Tree(
        species=species_input,
        dbh_inches=20,
        height_feet=50,
        canopy_spread_feet=30,
        condition_score=3,
        location=Location(0,0),
        context_factors=ContextFactors(0,0,0,"")
    )
    
    # Mock Env
    env = EnvironmentalData(0,0,0,0,"","",0,"")
    
    # Run _calc_drought_risk logic extraction
    base = 3
    matched_entry = None
    
    for entry in re.drought_db:
        # Debug print first few to see structure
        # print(entry) 
        if entry["species"].lower() in tree.species.lower() or entry["common_name"].lower() in tree.species.lower():
            base = entry.get("tolerance_score", 3)
            matched_entry = entry
            break
            
    if matched_entry:
        print(f"MATCH FOUND: {matched_entry['common_name']} ({matched_entry['species']})")
        print(f"Tolerance Score (Base): {base}")
    else:
        print("NO MATCH FOUND. Using Default Base 3.")

if __name__ == "__main__":
    test_match()
