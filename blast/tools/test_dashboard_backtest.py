import requests
import json
import sys

def test_backtest():
    # Use 2025-07-15
    url = "http://127.0.0.1:5000/api/pest-models?location=06517&date=2025-07-15"
    print(f"Fetching {url}...")
    
    try:
        r = requests.get(url)
        if r.status_code != 200:
            print(f"Failed: {r.status_code}")
            print(r.text)
            sys.exit(1)
            
        data = r.json()
        pests = data.get('pests', [])
        
        # Check Dollar Spot (Disease)
        ds = next((p for p in pests if p['id'] == 'dollar_spot'), None)
        if ds:
            risk = ds.get('current_assessment', {}).get('risk')
            msg = ds.get('current_assessment', {}).get('message')
            print(f"Dollar Spot Risk: {risk} ({msg})")
            if risk == 3:
                print("PASS: Dollar Spot is High Risk as expected.")
            else:
                print(f"FAIL: Dollar Spot should be High Risk (3). Got {risk}.")
        else:
            print("FAIL: Dollar Spot model not found.")

        # Check Winter Moth (Insect) - should be dormant in July
        wm = next((p for p in pests if p['id'] == 'winter_moth'), None)
        if wm:
            risk = wm.get('current_assessment', {}).get('risk')
            msg = wm.get('current_assessment', {}).get('message')
            gdd = wm.get('current_assessment', {}).get('gdd')
            print(f"Winter Moth Risk: {risk} ({msg}) GDD: {gdd}")
            if risk == 1:
                print("PASS: Winter Moth is Low Risk (Dormant) as expected.")
            else:
                print(f"FAIL: Winter Moth should be Low Risk. Got {risk}.")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_backtest()
