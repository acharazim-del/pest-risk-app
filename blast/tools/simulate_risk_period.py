import sys
import os
from pathlib import Path
import datetime

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from src.personal_notification_service import PersonalNotificationService
from src.risk_history import RiskHistory

def clean_db(db_path):
    if os.path.exists(db_path):
        os.remove(db_path)

def simulate():
    db_path = "test_risk_history.db"
    clean_db(db_path)
    
    service = PersonalNotificationService(db_path=db_path)
    
    # Define a test pest
    pest_id = "test_moth"
    pest_name = "Test Moth"
    
    print("Starting 7-Day Simulation...")
    
    start_date = datetime.date(2026, 6, 1)
    
    for day in range(7):
        current_date = (start_date + datetime.timedelta(days=day)).strftime("%Y-%m-%d")
        print(f"\n--- Day {day+1}: {current_date} ---")
        
        # Define Risk Level based on day
        if day < 3:
            risk = 1 # Low
            msg = "Low Risk"
        elif day == 3:
            risk = 2 # Moderate (Flip!)
            msg = "Moderate Risk (Emergence)"
        else:
            risk = 3 # High
            msg = "High Risk (Active)"
            
        # Construct mock pest data
        pests_data = [{
            'id': pest_id,
            'name': pest_name,
            'current_assessment': {
                'risk': risk,
                'message': msg,
                'gdd': 100 + (day * 50)
            }
        }]
        
        # 1. Process Logic (Should trigger immediate alert on day 4)
        service.process_daily_pests(pests_data, current_date)
        
        # 2. Daily Digest (Should show duration)
        service.generate_daily_digest(current_date)

    print("\nSimulation Complete.")
    clean_db(db_path)

if __name__ == "__main__":
    simulate()
