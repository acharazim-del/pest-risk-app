import requests
import json

def test_copilot_endpoint():
    # Hamden, CT
    lat = 41.41
    lon = -72.90
    
    # Variants to try
    urls = [
        f"https://casoilresource.lawr.ucdavis.edu/soilweb/rest/soilSeries?lat={lat}&lon={lon}",
        f"https://casoilresource.lawr.ucdavis.edu/soil_web/rest/soilSeries?lat={lat}&lon={lon}", # potential typo in instructions?
        f"https://casoilresource.lawr.ucdavis.edu/api/soilweb/rest/soilSeries?lat={lat}&lon={lon}",
        f"https://casoilresource.lawr.ucdavis.edu/soilweb/api/soil-map-2/service.php?lat={lat}&lon={lon}", # Previous one
        f"https://casoilresource.lawr.ucdavis.edu/gmap/soil-map.php?AS=1&lat={lat}&lon={lon}" # Map backend
    ]
    
    for url in urls:
        print(f"\nQuerying {url}...")
        try:
            response = requests.get(url, timeout=10)
            print(f"Status: {response.status_code}")
            if response.status_code == 200:
                try:
                    data = response.json()
                    print("SUCCESS: JSON received.")
                    print(json.dumps(data, indent=2))
                    break
                except:
                     print(f"Content (Not JSON): {response.text[:100]}...")
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    test_copilot_endpoint()
