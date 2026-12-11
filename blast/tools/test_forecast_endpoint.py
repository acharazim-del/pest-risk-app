import sys
import os
import json
from pathlib import Path

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.app import app

def test_forecast_endpoint():
    print("Testing /api/forecast endpoint...")
    
    with app.test_client() as client:
        # 1. Test with default params
        response = client.get('/api/forecast?lat=41.38&lon=-72.90')
        
        if response.status_code != 200:
            print(f"FAILED: Status Code {response.status_code}")
            print(response.get_data(as_text=True))
            return
            
        data = response.get_json()
        
        if not isinstance(data, list):
            print("FAILED: Response is not a list")
            return
            
        if len(data) == 0:
            print("WARNING: Empty data returned (API might be down or no data)")
            return

        # Check fields of first day
        day0 = data[0]
        required_fields = ['day_index', 'date', 'gdd', 'total_gdd', 'gdd_error', 'dollar_spot_risk', 'red_thread_risk', 'confidence']
        
        missing = [f for f in required_fields if f not in day0]
        if missing:
            print(f"FAILED: Missing fields: {missing}")
            return
            
        print("\nSUCCESS! Endpoint returned valid data.")
        print(f"Day 0 Sample: {json.dumps(day0, indent=2)}")
        
        # Check total GDD accumulation
        last_day = data[-1]
        print(f"\nFinal Forecast (Day 14):")
        print(f"Date: {last_day['date']}")
        print(f"Total GDD: {last_day['total_gdd']}")
        print(f"Error: +/- {last_day['gdd_error']}")

if __name__ == "__main__":
    test_forecast_endpoint()
