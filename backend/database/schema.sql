CREATE TABLE IF NOT EXISTS weather_hourly (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    temp REAL,
    rh REAL,
    rainfall REAL,
    leaf_wetness REAL
);

CREATE TABLE IF NOT EXISTS degree_days (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL UNIQUE,
    base_50 REAL,
    base_55 REAL,
    base_32 REAL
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
    data TEXT
);
