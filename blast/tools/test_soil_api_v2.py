import requests
import json

def test_soil_api():
    lat = 41.41
    lon = -72.90
    
    # List of candidate URLs for SoilWeb
    urls = [
        f"https://casoilresource.lawr.ucdavis.edu/gmap/soil-map.php?AS=1&lat={lat}&lon={lon}",
        f"https://casoilresource.lawr.ucdavis.edu/soil_web/reflector_api/soils.php?lat={lat}&lon={lon}",
        f"https://casoilresource.lawr.ucdavis.edu/api/soil-map-2/service.php?lat={lat}&lon={lon}", 
    ]
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }

    for url in urls:
        print(f"Trying: {url}")
        try:
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code == 200:
                print("SUCCESS!")
                try:
                    data = response.json()
                    print(json.dumps(data, indent=2)[:500])
                    break # Found one!
                except:
                    print(f"Content (not JSON): {response.text[:200]}")
            else:
                print(f"Failed: {response.status_code}")
        except Exception as e:
            print(f"Error: {e}")
            
if __name__ == "__main__":
    test_soil_api()
