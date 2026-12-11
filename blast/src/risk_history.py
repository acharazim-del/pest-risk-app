import sqlite3
import datetime
from pathlib import Path

class RiskHistory:
    def __init__(self, db_path=None):
        if db_path is None:
            base_dir = Path(__file__).parent.parent
            db_path = base_dir / "data" / "risk_history.db"
        
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """Initialize the database schema."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS daily_risk (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    pest_id TEXT NOT NULL,
                    pest_name TEXT NOT NULL,
                    risk_level INTEGER NOT NULL, -- 1=Low, 2=Moderate, 3=High
                    risk_score REAL,
                    details TEXT,
                    UNIQUE(date, pest_id)
                )
            ''')
            conn.commit()

    def log_daily_risk(self, date: str, pest_id: str, pest_name: str, risk_level: int, risk_score: float, details: str = ""):
        """
        Log a risk assessment for a specific date and pest.
        Overwrites if entry exists for that date/pest.
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO daily_risk (date, pest_id, pest_name, risk_level, risk_score, details)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (date, pest_id, pest_name, risk_level, risk_score, details))
            conn.commit()

    def get_risk_history(self, pest_id: str, limit: int = 30) -> list:
        """Get history for a specific pest."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM daily_risk 
                WHERE pest_id = ? 
                ORDER BY date DESC 
                LIMIT ?
            ''', (pest_id, limit))
            return [dict(row) for row in cursor.fetchall()]

    def get_daily_summary(self, date: str) -> list:
        """Get all risks for a specific date."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM daily_risk 
                WHERE date = ?
            ''', (date,))
            return [dict(row) for row in cursor.fetchall()]

    def get_risk_duration(self, pest_id: str, target_date: str) -> int:
        """
        Calculate how many consecutive days (ending on target_date) 
        the risk has been at Moderate (2) or High (3).
        Returns 0 if current risk is Low (1).
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # Get history up to target date
            cursor.execute('''
                SELECT date, risk_level FROM daily_risk 
                WHERE pest_id = ? AND date <= ?
                ORDER BY date DESC
            ''', (pest_id, target_date))
            
            rows = cursor.fetchall()
            
            if not rows:
                return 0
                
            # Check current status
            if rows[0]['risk_level'] < 2:
                return 0
                
            duration = 0
            # Iterate backwards
            # Note: This assumes daily entries. If we skip a day, logic might need adjustment.
            # For MVP, we assume consecutive entries imply consecutive days or just count entries.
            # Ideally we check date continuity, but let's keep it simple: count consecutive records with risk >= 2
            
            for row in rows:
                if row['risk_level'] >= 2:
                    duration += 1
                else:
                    break
            
            return duration
