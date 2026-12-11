import sys
import os
sys.path.append(os.getcwd())

from src.database import get_db

def check_db():
    print("Checking database...")
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT count(*) FROM weather_hourly")
    count = cursor.fetchone()[0]
    print(f"Total hourly weather records: {count}")
    
    if count > 0:
        cursor.execute("SELECT * FROM weather_hourly LIMIT 5")
        rows = cursor.fetchall()
        print("Sample data:")
        for row in rows:
            print(dict(row))
            
    conn.close()

if __name__ == "__main__":
    check_db()
