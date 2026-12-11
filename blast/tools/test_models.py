import sys
import os
import sqlite3
from datetime import datetime
sys.path.append(os.getcwd())

from src.database import get_db
from src.gdd import update_daily_gdd, get_cumulative_gdd
from src.model_registry import ModelRegistry

def populate_mock_history(station_id, base_temp=70):
    """
    Populates 30 days of warm weather to drive up GDD.
    """
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM weather_hourly WHERE station_id = ?", (station_id,))
    cursor.execute("DELETE FROM daily_summary WHERE station_id = ?", (station_id,))
    cursor.execute("DELETE FROM pest_status")
    
    # Insert 30 days of data starting from 2024-05-01
    records = []
    current_date = datetime(2024, 5, 1)
    
    # Insert 30 days of data using timedelta loop
    from datetime import timedelta
    current_year = datetime.now().year
    start = datetime(current_year, 5, 1)
    
    for i in range(30):
        d = start + timedelta(days=i)
        ds = d.strftime("%Y-%m-%d")
        # 12:00 PM - High
        records.append((f"{ds}T12:00:00", 85.0, 60.0, 0.0, 0.0, station_id))
        # 04:00 AM - Low
        records.append((f"{ds}T04:00:00", 65.0, 95.0, 0.0, 1.0, station_id))
        
    cursor.executemany(
        "INSERT INTO weather_hourly (timestamp, temp, rh, rainfall, leaf_wetness, station_id) VALUES (?, ?, ?, ?, ?, ?)",
        records
    )
    conn.commit()
    conn.close()
    print("Populated 30 days of warm weather data.")

def test_pipeline():
    station_id = "test_model_station"
    populate_mock_history(station_id)
    
    print("Running GDD update...")
    update_daily_gdd(station_id)
    
    gdd = get_cumulative_gdd(50, station_id, "2024-01-01")
    print(f"Cumulative GDD (Base 50): {gdd}")
    # (85+65)/2 - 50 = 25 GDD/day * 30 days = 750 GDD.
    
    print("Running Model Registry...")
    registry = ModelRegistry()
    registry.run_enabled_models(station_id)
    
    print("\n--- Model Results ---")
    results = registry.get_results()
    for res in results:
        print(f"{res['pest_name']}: Level {res['risk_level']} - {res['reason']}")
        
    # Validation
    # GDD ~750.
    # Insects.py:
    # Cutworm: 300<=750<=900 -> Level 3 "Larval feeding window"
    # Scab/Rust: High RH in morning (95%) -> might trigger risk
    
    cutworm = next((r for r in results if r['pest_name'] == "Cutworms"), None)
    if cutworm and cutworm['risk_level'] == 3:
        print("PASS: Cutworm risk correctly identified.")
    else:
        print(f"FAIL: Cutworm risk expected 3, got {cutworm}")

if __name__ == "__main__":
    test_pipeline()
