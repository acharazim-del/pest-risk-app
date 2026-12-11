import datetime
from .risk_history import RiskHistory
# NOTE: Circular import of `from .app import app` was removed here.
# This service should not depend on app.py. If integration with Flask is
# needed, app.py should call this service, not the other way around.

# Mock Email Service
class EmailService:
    @staticmethod
    def send_email(subject, body):
        print(f"\n--- [MOCK EMAIL SENT] ---\nSubject: {subject}\nBody:\n{body}\n---------------------------")

class PersonalNotificationService:
    def __init__(self, db_path=None):
        self.history = RiskHistory(db_path)
        self.email_service = EmailService()

    def process_daily_pests(self, pests_data: list, date: str):
        """
        Process a list of pest dictionaries (from registry/api) for a given date.
        """
        alerts = []
        
        for pest in pests_data:
            pest_id = pest.get('id')
            pest_name = pest.get('name')
            
            # Extract assessment from the pest object
            # The structure from app.py /api/pest-models puts it in 'current_assessment'
            assessment = pest.get('current_assessment', {})
            risk_level = assessment.get('risk', 1) # Default to Low
            risk_msg = assessment.get('message', '')
            gdd = assessment.get('gdd', 0)
            
            # 1. Check for change from yesterday
            prev_history = self.history.get_risk_history(pest_id, limit=1)
            prev_risk = prev_history[0]['risk_level'] if prev_history else 1
            
            # Log today's risk
            self.history.log_daily_risk(
                date=date,
                pest_id=pest_id,
                pest_name=pest_name,
                risk_level=risk_level,
                risk_score=gdd, # capturing GDD as score
                details=risk_msg
            )
            
            # 2. Detect Flip (Low -> Med/High)
            if prev_risk < 2 and risk_level >= 2:
                alerts.append(f"[ALERT] {pest_name} Risk Increased to {'HIGH' if risk_level==3 else 'MODERATE'}! ({risk_msg})")
                
        # Send Immediate Alerts if any
        if alerts:
            self.email_service.send_email(
                subject=f"[ALERT] B.L.A.S.T. Risk Alert - {date}",
                body="\n".join(alerts)
            )

    def generate_daily_digest(self, date: str):
        """
        Generate a 7am daily digest of all current risks.
        """
        summary = self.history.get_daily_summary(date)
        
        high_risk_items = []
        med_risk_items = []
        
        for item in summary:
            risk_level = item['risk_level']
            if risk_level >= 2:
                pest_id = item['pest_id']
                duration = self.history.get_risk_duration(pest_id, date)
                
                msg = f"- {item['pest_name']}: {item['details']} (Duration: {duration} days)"
                
                if risk_level == 3:
                    high_risk_items.append(msg)
                else:
                    med_risk_items.append(msg)
        
        if not high_risk_items and not med_risk_items:
            # Maybe send a "All Clear" or just skip?
            # User asked for "all indicators in the medium or high range"
            print(f"No risks to report for {date}.")
            return

        body_lines = [f"Daily Risk Digest for {date}\n"]
        
        if high_risk_items:
            body_lines.append("[HIGH RISK]:")
            body_lines.extend(high_risk_items)
            body_lines.append("")
            
        if med_risk_items:
            body_lines.append("[MODERATE RISK]:")
            body_lines.extend(med_risk_items)
            
        self.email_service.send_email(
            subject=f"[DIGEST] B.L.A.S.T. Daily Digest - {date}",
            body="\n".join(body_lines)
        )
