import json

def calculate_mock_risk(tree_data, environmental_data):
    """
    Mock implementation of the Risk Scoring SOP.
    """
    print("--- Mock Risk Engine ---")
    print(f"Analyzing {tree_data.get('species')}...")
    
    # 1. Mock Drought Risk
    # In real tool, look up species tolerance.
    # Here, assume Moderate tolerance (Score 3 base)
    drought_base = 3 
    precip = environmental_data.get('daily_summary', {}).get('precip_sum', 0)
    
    # Simple logic: if no rain, add risk
    drought_risk = drought_base + (2 if precip < 0.1 else 0)
    
    # 2. Mock Structural Risk
    condition = tree_data.get('condition_score', 3)
    structural_base = (6 - condition) * 1.5
    wind = environmental_data.get('daily_summary', {}).get('max_wind', 0)
    
    # Add wind risk
    structural_risk = structural_base + (1 if wind > 20 else 0)
    
    # 3. Mock Pest Risk
    # Placeholder
    pest_risk = 2
    
    # 4. Aggregate
    total_score = (drought_risk * 0.5) + (structural_risk * 0.3) + (pest_risk * 0.2)
    
    return {
        "drought_risk": drought_risk,
        "structural_risk": structural_risk,
        "pest_risk": pest_risk,
        "aggregated_score": round(total_score, 2),
        "risk_level": "High" if total_score > 7 else "Moderate" if total_score > 4 else "Low"
    }

if __name__ == "__main__":
    # Mock Data
    mock_tree = {"species": "Oak", "condition_score": 4}
    mock_env = {"daily_summary": {"precip_sum": 0.0, "max_wind": 15}}
    
    result = calculate_mock_risk(mock_tree, mock_env)
    print(json.dumps(result, indent=2))
