import sys
import os
from flask import Flask

# Add src to path
sys.path.append(os.getcwd())

try:
    from src.app import app
    
    # Create a test client
    with app.test_client() as client:
        print("Sending GET request to /api/pest-models...")
        response = client.get('/api/pest-models')
        
        if response.status_code == 200:
            print("SUCCESS: API returned 200 OK")
            data = response.get_json()
            pests = data.get('pests', [])
            print(f"Returned {len(pests)} pests.")
            
            # Check for tick
            tick = next((p for p in pests if p['id'] == 'tick'), None)
            if tick:
                print("Tick model present.")
                print(f"Tick Risk: {tick.get('current_assessment', {}).get('risk')}")
            else:
                print("FAILURE: Tick model not found in response.")
        else:
            print(f"FAILURE: API returned status {response.status_code}")
            print(response.get_data(as_text=True))

except Exception as e:
    print(f"CRITICAL FAILURE: {e}")
    import traceback
    traceback.print_exc()
