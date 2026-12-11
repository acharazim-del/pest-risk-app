import sys
import os
import sqlite3
sys.path.append(os.getcwd())

from src.database import get_db
from src.gdd import update_daily_gdd, get_cumulative_gdd

def test_gdd():
    print("Testing GDD Calculation...")
    conn = get_db()
    cursor = conn.cursor()
    
    # 1. Clear tables for test
    cursor.execute("DELETE FROM weather_hourly")
    cursor.execute("DELETE FROM daily_summary")
    
    # 2. Insert Mock Data
    station_id = "test_station"
    days = ["2024-06-01", "2024-06-02"]
    
    # Day 1: Max 86, Min 50. Avg = 68. Base 50 => 18.
    # We simulate this by just inserting one record with 86 and one with 50 for the day?
    # No, min/max is over the whole day.
    # Let's insert a few hours.
    
    # Day 1
    cursor.execute("INSERT INTO weather_hourly (timestamp, temp, rh, rainfall, leaf_wetness, station_id) VALUES (?, ?, ?, ?, ?, ?)", 
                   ("2024-06-01T12:00:00", 86.0, 50.0, 0.0, 0.0, station_id))
    cursor.execute("INSERT INTO weather_hourly (timestamp, temp, rh, rainfall, leaf_wetness, station_id) VALUES (?, ?, ?, ?, ?, ?)", 
                   ("2024-06-01T04:00:00", 50.0, 90.0, 0.0, 0.0, station_id))
                   
    # Day 2: Max 60, Min 40. Avg = 50. Base 50 => 0.
    cursor.execute("INSERT INTO weather_hourly (timestamp, temp, rh, rainfall, leaf_wetness, station_id) VALUES (?, ?, ?, ?, ?, ?)", 
                   ("2024-06-02T12:00:00", 60.0, 60.0, 0.1, 0.0, station_id))
    cursor.execute("INSERT INTO weather_hourly (timestamp, temp, rh, rainfall, leaf_wetness, station_id) VALUES (?, ?, ?, ?, ?, ?)", 
                   ("2024-06-02T04:00:00", 40.0, 80.0, 0.2, 0.0, station_id))
    
    conn.commit()
    conn.close()
    
    print("Inserted mock weather data.")
    
    # 3. Update GDD
    print("Running update_daily_gdd...")
    update_daily_gdd(station_id)
    
    # 4. Verify Daily Summary
    print("Verifying daily_summary...")
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM daily_summary WHERE station_id = ? ORDER BY date", (station_id,))
    rows = cursor.fetchall()
    
    for row in rows:
        print(dict(row))
        
    # Check values
    # Day 1
    r1 = rows[0]
    expected_gdd_50 = (86 + 50) / 2 - 50 # = 18.0
    if abs(r1["gdd_base_50"] - expected_gdd_50) > 0.1:
        print(f"FAIL: Day 1 GDD50 expected {expected_gdd_50}, got {r1['gdd_base_50']}")
    else:
        print("PASS: Day 1 GDD50 correct.")
        
    # Day 2
    r2 = rows[1]
    expected_gdd_50_d2 = max(0, (60 + 40) / 2 - 50) # = 0.0
    if abs(r2["gdd_base_50"] - expected_gdd_50_d2) > 0.1:
        print(f"FAIL: Day 2 GDD50 expected {expected_gdd_50_d2}, got {r2['gdd_base_50']}")
    else:
        print("PASS: Day 2 GDD50 correct.")

    # 5. Check Cumulative
    print("\nChecking Cumulative GDD (Base 50)...")
    total = get_cumulative_gdd(50, station_id, start_date="2024-01-01")
    print(f"Total Cumulative: {total}")
    
    if abs(total - 18.0) > 0.1:
        print(f"FAIL: Cumulative expected 18.0, got {total}")
    else:
        print("PASS: Cumulative GDD correct.")
        
    conn.close()

if __name__ == "__main__":
    test_gdd()
