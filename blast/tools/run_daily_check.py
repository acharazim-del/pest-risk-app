import sys
import os
import datetime
import json
from pathlib import Path

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from src.app import app
from src.personal_notification_service import PersonalNotificationService

def run_check(location="06517", date=None):
    """
    Runs the daily check for a specific location.
    If date is None, uses today.
    """
    if date is None:
        date = datetime.date.today().strftime("%Y-%m-%d")
        
    print(f"--- Running Daily Check for {date} at {location} ---")
    
    # 1. Fetch Pest Data via App API (avoids code duplication)
    # Using test_client to simulate a request
    with app.test_client() as client:
        try:
            # We need to force the context to get data
            resp = client.get(f'/api/pest-models?location={location}&date={date}')
            if resp.status_code != 200:
                print(f"Error fetching pest data: {resp.status_code}")
                print(resp.data)
                return
            
            data = json.loads(resp.data)
            pests = data.get('pests', [])
            print(f"Retrieved data for {len(pests)} pests.")
            
        except Exception as e:
            print(f"API Error: {e}")
            return

    # 2. Process Notifications
    service = PersonalNotificationService()
    
    print("Processing risks...")
    service.process_daily_pests(pests, date)
    
    print("Generating digest...")
    service.generate_daily_digest(date)
    
    print("Done.")

if __name__ == "__main__":
    # Allow arguments: location, date
    import argparse
    parser = argparse.ArgumentParser(description='Run Daily B.L.A.S.T. Check')
    parser.add_argument('--location', type=str, default='06517', help='Zip code or lat,lon')
    parser.add_argument('--date', type=str, help='YYYY-MM-DD (default: today)')
    
    args = parser.parse_args()
    
    run_check(args.location, args.date)
