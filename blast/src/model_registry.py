import json
from datetime import datetime
from .database import get_db
from .pest_models import ALL_MODELS

class ModelRegistry:
    def __init__(self):
        self.models = {name: func for name, func in ALL_MODELS}

    def get_enabled_models(self):
        """Returns a list of enabled model names."""
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = 'enabled_models'")
        row = cursor.fetchone()
        conn.close()
        
        if row and row["value"]:
            try:
                return json.loads(row["value"])
            except json.JSONDecodeError:
                return []
        # Default: All enabled if nothing set? Or empty?
        # Let's default to ALL enabled for better UX out of box
        return list(self.models.keys())

    def set_enabled_models(self, model_names: list):
        """Updates the list of enabled models."""
        conn = get_db()
        cursor = conn.cursor()
        json_str = json.dumps(model_names)
        cursor.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('enabled_models', ?)",
            (json_str,)
        )
        conn.commit()
        conn.close()

    def run_enabled_models(self, station_id: str = None):
        """Runs all enabled models and updates pest_status table."""
        enabled = self.get_enabled_models()
        conn = get_db()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        
        results = []
        for name in enabled:
            func = self.models.get(name)
            if func:
                try:
                    risk_level, reason = func(station_id)
                    results.append((name, risk_level, reason, now))
                except Exception as e:
                    print(f"Error running model '{name}': {e}")
                    results.append((name, 0, f"Error: {e}", now))

        if results:
            cursor.executemany(
                """
                INSERT INTO pest_status (pest_name, risk_level, reason, last_updated)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(pest_name) DO UPDATE SET
                    risk_level = excluded.risk_level,
                    reason = excluded.reason,
                    last_updated = excluded.last_updated
                """,
                results
            )
            conn.commit()
        conn.close()
        return len(results)

    def get_results(self):
        """Retrieves current pest risk status."""
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM pest_status ORDER BY risk_level DESC, pest_name ASC")
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
