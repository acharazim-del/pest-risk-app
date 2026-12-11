import requests
import json
import sys

def test_api():
    url = "http://127.0.0.1:5000/api/assess"
    payload = {
        "species": "Sugar Maple",
        "dbh": 24,
        "height": 60,
        "spread": 40,
        "condition": 2,
        "lat": 41.38, # Hamden, CT
        "lon": -72.90,
        "notes": "Test Tree",
        "roadway": 0,
        "structure": 1,
        "roots": 0,
        "date": "2022-08-15" # Known drought summer
    }
    
    try:
        print(f"Sending POST to {url}...")
        response = requests.post(url, json=payload)
        
        if response.status_code == 200:
            print(f"SUCCESS: API returned {response.status_code}")
            result = response.json()
            print(f"\nFull Response:")
            print(json.dumps(result, indent=2))
        else:
            print(f"FAIL: API returned {response.status_code}")
            print(response.text)
            sys.exit(1)
            
    except Exception as e:
        print(f"ERROR: Could not connect to API: {e}")
        sys.exit(1)

if __name__ == "__main__":
    test_api()
