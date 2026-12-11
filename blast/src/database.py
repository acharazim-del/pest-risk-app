import os
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "pests.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS weather_hourly (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    temp REAL,
    rh REAL,
    dew_point REAL,
    rainfall REAL,
    leaf_wetness REAL,
    wind_speed REAL,
    cloud_cover INTEGER,
    et0 REAL,
    soil_temp_0_7 REAL,
    soil_moisture_0_7 REAL,
    soil_moisture_7_28 REAL,
    soil_moisture_28_100 REAL,
    station_id TEXT,
    UNIQUE(timestamp, station_id)
);

CREATE TABLE IF NOT EXISTS daily_summary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    station_id TEXT,
    tmax REAL,
    tmin REAL,
    gdd_base_50 REAL,
    gdd_base_32 REAL,
    gdd_base_55 REAL,
    gdd_simple_50 REAL,
    rainfall_total REAL,
    et0_total REAL,
    soil_temp_mean REAL,
    soil_moisture_surface REAL,
    soil_moisture_root REAL,
    UNIQUE(date, station_id)
);

CREATE TABLE IF NOT EXISTS historical_daily_climate (
    date TEXT NOT NULL,
    station_id TEXT NOT NULL,
    tmax REAL,
    tmin REAL,
    precip REAL,
    et0 REAL,
    soil_moisture_surface REAL,
    soil_moisture_root REAL,
    PRIMARY KEY (date, station_id)
);

CREATE TABLE IF NOT EXISTS pest_status (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pest_name TEXT NOT NULL UNIQUE,
    risk_level INTEGER,
    reason TEXT,
    last_updated TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE,
    value TEXT
);

CREATE TABLE IF NOT EXISTS regional_alerts (
    source TEXT NOT NULL,
    pest_id TEXT NOT NULL,
    status TEXT,
    title TEXT,
    snippet TEXT,
    url TEXT,
    observed_date TEXT,
    metric_value REAL,
    metric_baseline REAL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (source, pest_id)
);
"""

_MIGRATIONS = {
    "weather_hourly": [
        ("dew_point", "REAL"),
        ("et0", "REAL"),
        ("soil_temp_0_7", "REAL"),
        ("soil_moisture_0_7", "REAL"),
        ("soil_moisture_7_28", "REAL"),
        ("soil_moisture_28_100", "REAL"),
    ],
    "daily_summary": [
        ("tmax", "REAL"),
        ("tmin", "REAL"),
        ("gdd_simple_50", "REAL"),
        ("et0_total", "REAL"),
        ("soil_temp_mean", "REAL"),
        ("soil_moisture_surface", "REAL"),
        ("soil_moisture_root", "REAL"),
    ],
}

_INITIALIZED_PATHS: set[Path] = set()


def _ensure_migrations(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.executescript(SCHEMA)
    for table, cols in _MIGRATIONS.items():
        existing = {
            row[1] for row in cur.execute(f"PRAGMA table_info({table})").fetchall()
        }
        for col_name, col_type in cols:
            if col_name not in existing:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")
    conn.commit()


def get_db() -> sqlite3.Connection:
    if not DB_PATH.parent.exists():
        os.makedirs(DB_PATH.parent, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    if DB_PATH not in _INITIALIZED_PATHS:
        _ensure_migrations(conn)
        _INITIALIZED_PATHS.add(DB_PATH)
    return conn


def init_db() -> None:
    conn = get_db()
    try:
        _ensure_migrations(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Database initialized at {DB_PATH}")
