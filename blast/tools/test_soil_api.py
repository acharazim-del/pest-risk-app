import requests
import json

def test_soil_api():
    # Hamden, CT coordinates
    lat = 41.41
    lon = -72.90
    
    # UC Davis SoilWeb API (PHP legacy endpoint often works better for simple GET)
    url = "https://casoilresource.lawr.ucdavis.edu/soilweb/api/soil-map-2/index.php"
    # Or try the WSS Access one if this fails, but let's try a few variants
    
    # Actually, let's try the one documented in typical consumer apps
    urls_to_try = [
        "https://casoilresource.lawr.ucdavis.edu/api/soil-map-2/service.php",
        "https://casoilresource.lawr.ucdavis.edu/soil_web/api/soil_map.php",
        "https://casoilresource.lawr.ucdavis.edu/gmap/soil-map.php"
    ]
    
    # Specific known working WMS/JSON endpoint for point data:
    # https://casoilresource.lawr.ucdavis.edu/api/soil-map-2/
    # Maybe it needs /index.php?
    
    # Let's try the GMap one which returns JSON for a point
    url = "https://casoilresource.lawr.ucdavis.edu/api/soil-map-2/service.php"
    params = {
        "lat": lat,
        "lon": lon
    }
    
    print(f"Querying {url} for {lat}, {lon}...")
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        
        data = response.json()
        print("Response received.")
        
        # Pretty print a snippet
        print(json.dumps(data, indent=2)[:500] + "...")
        
        # Check for key fields
        if "layers" in data:
             print("\nLayers found.")
             for layer in data["layers"]:
                 print(f"Layer type: {layer.get('type')}")
                 # usually 'mapunit' is what we want
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_soil_api()
