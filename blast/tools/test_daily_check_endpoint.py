import sys
import os
import datetime
import json
from pathlib import Path

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from src.app import app

def test_endpoint():
    print("Testing /api/run-daily-check endpoint...")
    
    with app.test_client() as client:
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        # Test Case 1: Default (Today, Hamden)
        payload = {
            "location": "06517",
            "date": today
        }
        
        try:
            response = client.post(
                '/api/run-daily-check',
                data=json.dumps(payload),
                content_type='application/json'
            )
            
            print(f"Status Code: {response.status_code}")
            print(f"Response: {response.data.decode('utf-8')}")
            
            if response.status_code == 200:
                print("[PASS] Endpoint Test Passed")
            else:
                print("[FAIL] Endpoint Test Failed")
                
        except Exception as e:
            print(f"[ERROR] Error: {e}")

if __name__ == "__main__":
    test_endpoint()
