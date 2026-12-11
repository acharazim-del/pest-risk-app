import sys
import os
sys.path.append(os.getcwd())

from src.weather_service import WeatherService

def test_weather():
    print("Initializing WeatherService...")
    ws = WeatherService()
    
    # Test Location: Near Hamden (Lockwood Farm is ~41.408, -72.903)
    lat, lon = 41.41, -72.90
    print(f"\n--- Fetching Weather for {lat}, {lon} (Should be Hamden) ---")
    data = ws.fetch_weather(lat, lon)
    print(f"Forecast Description: {data.forecast_description}")
    print(f"Temp: {data.temperature}F")
    
    # Test Location: Near Windsor (Valley Lab is ~41.874, -72.646)
    lat, lon = 41.88, -72.65
    print(f"\n--- Fetching Weather for {lat}, {lon} (Should be Windsor) ---")
    data = ws.fetch_weather(lat, lon)
    print(f"Forecast Description: {data.forecast_description}")
    print(f"Temp: {data.temperature}F")

if __name__ == "__main__":
    test_weather()
