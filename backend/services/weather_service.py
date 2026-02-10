import datetime as dt
from typing import Any, Dict

import requests

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
LAT = 41.575
LON = -72.449


def fetch_weather() -> Dict[str, Any]:
    params = {
        "latitude": LAT,
        "longitude": LON,
        "hourly": "temperature_2m,relativehumidity_2m,precipitation",
        "timezone": "America/New_York",
    }
    response = requests.get(OPEN_METEO_URL, params=params, timeout=15)
    response.raise_for_status()
    return response.json()


def fetch_and_store_latest_weather(db) -> None:
    data = fetch_weather()
    times = data["hourly"]["time"]
    temps = data["hourly"]["temperature_2m"]
    rhs = data["hourly"]["relativehumidity_2m"]
    rainfall = data["hourly"]["precipitation"]

    cur = db.cursor()
    for timestamp, temp, rh, rain in zip(times, temps, rhs, rainfall):
        cur.execute(
            """
            INSERT INTO weather_hourly (timestamp, temp, rh, rainfall, leaf_wetness)
            VALUES (?, ?, ?, ?, ?)
            """,
            (timestamp, temp, rh, rain, None),
        )
    db.commit()
