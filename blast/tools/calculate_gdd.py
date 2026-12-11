"""
GDD Calculator - Calculate Growing Degree Days from temperature data

Uses widely accepted GDD calculation methods:
1. Simple Average Method (most common for insects)
2. Modified Average Method (handles temps below base)
3. Sine Curve Method (more accurate but complex)

Data source: Open-Meteo Archive API for historical temperatures
"""

import requests
from datetime import datetime, timedelta
from typing import Tuple, List

def calc_gdd_simple(tmax: float, tmin: float, base_temp: float) -> float:
    """
    Simple Average Method
    GDD = ((Tmax + Tmin) / 2) - Tbase
    
    Most common for insects and many agricultural applications.
    """
    avg_temp = (tmax + tmin) / 2.0
    return max(0.0, avg_temp - base_temp)

def calc_gdd_modified(tmax: float, tmin: float, base_temp: float, upper_threshold: float = 86.0) -> float:
    """
    Modified Average Method
    - If Tmin < Tbase, set Tmin = Tbase
    - If Tmax > Upper, set Tmax = Upper
    - Then: GDD = ((Tmax + Tmin) / 2) - Tbase
    
    More accurate for extreme temperatures.
    """
    tmin_adj = max(tmin, base_temp)
    tmax_adj = min(tmax, upper_threshold)
    avg_temp = (tmax_adj + tmin_adj) / 2.0
    return max(0.0, avg_temp - base_temp)

def fetch_daily_temps(lat: float, lon: float, start_date: str, end_date: str) -> List[Tuple[str, float, float]]:
    """
    Fetch daily temperature data from Open-Meteo Archive API
    
    Returns list of (date, tmax, tmin) tuples
    """
    url = "https://archive-api.open-meteo.com/v1/archive"
    
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start_date,
        "end_date": end_date,
        "daily": "temperature_2m_max,temperature_2m_min",
        "temperature_unit": "fahrenheit",
        "timezone": "auto"
    }
    
    response = requests.get(url, params=params)
    response.raise_for_status()
    data = response.json()
    
    daily = data['daily']
    dates = daily['time']
    tmax_list = daily['temperature_2m_max']
    tmin_list = daily['temperature_2m_min']
    
    return list(zip(dates, tmax_list, tmin_list))

def calculate_cumulative_gdd(lat: float, lon: float, target_date: str, base_temp: float = 50.0, method: str = 'simple') -> float:
    """
    Calculate cumulative GDD from Jan 1 to target date
    
    Args:
        lat: Latitude
        lon: Longitude  
        target_date: End date (YYYY-MM-DD)
        base_temp: Base temperature for GDD calculation (default 50°F)
        method: 'simple' or 'modified'
    
    Returns:
        Cumulative GDD value
    """
    # Determine year and start date
    target = datetime.strptime(target_date, '%Y-%m-%d')
    start_date = f"{target.year}-01-01"
    
    # Fetch temperature data
    temps = fetch_daily_temps(lat, lon, start_date, target_date)
    
    # Calculate daily GDD and sum
    total_gdd = 0.0
    for date, tmax, tmin in temps:
        if tmax is None or tmin is None:
            continue
            
        if method == 'modified':
            gdd = calc_gdd_modified(tmax, tmin, base_temp)
        else:
            gdd = calc_gdd_simple(tmax, tmin, base_temp)
        
        total_gdd += gdd
    
    return round(total_gdd, 1)

if __name__ == "__main__":
    # Test the calculator
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python calculate_gdd.py <YYYY-MM-DD> [lat] [lon] [base_temp]")
        print("\nExample: python calculate_gdd.py 2024-07-15 41.38 -72.90 50")
        print("\nDefault: Hamden, CT (41.38, -72.90), Base 50°F")
        sys.exit(1)
    
    target_date = sys.argv[1]
    lat = float(sys.argv[2]) if len(sys.argv) > 2 else 41.38
    lon = float(sys.argv[3]) if len(sys.argv) > 3 else -72.90
    base = float(sys.argv[4]) if len(sys.argv) > 4 else 50.0
    
    print(f"\n[GDD Calculator] Calculating GDD for {target_date}")
    print(f"Location: {lat}, {lon}")
    print(f"Base Temperature: {base}F")
    print("\n" + "="*50)
    
    try:
        gdd = calculate_cumulative_gdd(lat, lon, target_date, base, method='simple')
        print(f"\n[SUCCESS] Cumulative GDD (Simple Method): {gdd}")
        
        gdd_modified = calculate_cumulative_gdd(lat, lon, target_date, base, method='modified')
        print(f"[SUCCESS] Cumulative GDD (Modified Method): {gdd_modified}")
        
        print("\n" + "="*50)
    except Exception as e:
        print(f"\n[ERROR] {e}")
