import json
import os
import sys

def test_registry():
    try:
        registry_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'pest_registry.json')
        with open(registry_path, 'r') as f:
            registry = json.load(f)
        
        print(f"Successfully loaded registry with {len(registry['pests'])} pests.")
        print("-" * 50)
        
        new_insects = [
            "hemlock_elongate_scale", 
            "hemlock_woolly_adelgid", 
            "prunicola_scale", 
            "magnolia_scale"
        ]
        
        found_count = 0
        for pest in registry['pests']:
            if pest['id'] in new_insects:
                print(f"✅ Found: {pest['name']} ({pest['scientific_name']})")
                print(f"   Category: {pest.get('category')} | Type: {pest.get('pest_type')}")
                found_count += 1
                
        if found_count == 4:
            print("\nSUCCESS: All 4 new ornamental insects found.")
            sys.exit(0)
        else:
            print(f"\nFAILURE: Only found {found_count}/4 new insects.")
            sys.exit(1)
            
    except Exception as e:
        print(f"ERROR: {e}")
        sys.exit(1)

if __name__ == "__main__":
    test_registry()
