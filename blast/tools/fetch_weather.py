import requests
import json
from datetime import datetime, timedelta

def get_weather_data(lat, lon):
    """
    Fetches weather data from Open-Meteo API.
    """
    # Base URL for Forecast
    url = "https://api.open-meteo.com/v1/forecast"
    
    # Parameters for the API call
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ["temperature_2m", "relative_humidity_2m", "precipitation_probability", "windspeed_10m"],
        "daily": ["temperature_2m_max", "temperature_2m_min", "precipitation_sum", "windspeed_10m_max"],
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "auto"
    }

    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        
        # Simple extraction for demo (current/upcoming)
        # In a real scenario, we'd process this more robustly
        
        # Get today's daily forecast
        daily = data.get("daily", {})
        
        extracted_data = {
            "latitude": data.get("latitude"),
            "longitude": data.get("longitude"),
            "timezone": data.get("timezone"),
            "daily_summary": {
                "max_temp": daily.get("temperature_2m_max", [])[0],
                "min_temp": daily.get("temperature_2m_min", [])[0],
                "precip_sum": daily.get("precipitation_sum", [])[0],
                "max_wind": daily.get("windspeed_10m_max", [])[0]
            }
        }
        
        return extracted_data

    except requests.exceptions.RequestException as e:
        return {"error": str(e)}

if __name__ == "__main__":
    # Test with a sample location (e.g., New York City)
    lat = 40.7128
    lon = -74.0060
    
    print(f"Fetching weather for Lat: {lat}, Lon: {lon}...")
    result = get_weather_data(lat, lon)
    print(json.dumps(result, indent=2))
