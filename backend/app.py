from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from database.db import get_db, init_db
from services.weather_service import fetch_and_store_latest_weather
from services.risk_engine import run_all_models, get_all_pest_status, get_pest_status

app = FastAPI(title="SE CT Pest Risk App")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/api/pests")
def list_pests():
    db = get_db()
    return get_all_pest_status(db)


@app.get("/api/pests/{pest_name}")
def pest_detail(pest_name: str):
    db = get_db()
    pest = get_pest_status(db, pest_name)
    if pest is None:
        raise HTTPException(status_code=404, detail="Pest not found")
    return pest


@app.get("/api/weather/today")
def weather_today():
    db = get_db()
    cur = db.cursor()
    cur.execute(
        """
        SELECT *
        FROM weather_hourly
        ORDER BY timestamp DESC
        LIMIT 24
        """
    )
    rows = cur.fetchall()
    return [dict(row) for row in rows]


@app.post("/api/run-daily")
def run_daily():
    db = get_db()
    fetch_and_store_latest_weather(db)
    run_all_models(db)
    return {"status": "ok"}


@app.post("/api/settings")
def save_settings(settings: dict):
    db = get_db()
    cur = db.cursor()
    cur.execute("DELETE FROM settings")
    cur.execute(
        "INSERT INTO settings (data) VALUES (?)",
        (str(settings),),
    )
    db.commit()
    return {"status": "saved"}


@app.post("/api/alerts/test")
def test_alert():
    return {"status": "test alert triggered"}
