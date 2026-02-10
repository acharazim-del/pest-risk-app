import os
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "pest_risk.db"


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_db()
    schema_file = Path(__file__).resolve().parent / "schema.sql"
    with schema_file.open("r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    conn.close()
