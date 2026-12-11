import sys
import os
sys.path.append(os.getcwd())

from src.risk_engine import RiskEngine

def test_search():
    print("Initializing RiskEngine...")
    re = RiskEngine()
    
    print("\n--- Test 1: Search for 'Ash' (Matrix) ---")
    results = re.search_pests("Ash")
    print(f"Found {len(results)} results.")
    for r in results:
        print(f"  [{r['source']}] {r['match']}")
        
    print("\n--- Test 2: Search for 'Tick' (Library) ---")
    results = re.search_pests("Tick")
    print(f"Found {len(results)} results.")
    for r in results:
        print(f"  [{r['source']}] {r['match']}")

    if len(results) > 0:
        print("\n[SUCCESS] Search returned results.")
    else:
        print("\n[FAILURE] Search returned no results.")

if __name__ == "__main__":
    test_search()
