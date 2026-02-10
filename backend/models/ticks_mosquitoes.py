from .degree_days import get_cumulative_dd


def tick_risk(db):
    gdd = get_cumulative_dd(db, "base_32")
    if 400 <= gdd <= 1400:
        return 3, f"Peak tick nymph activity (GDD={gdd:.0f})"
    if 200 <= gdd < 400 or 1400 < gdd <= 2000:
        return 2, f"Moderate tick activity (GDD={gdd:.0f})"
    return 1, f"Low tick activity (GDD={gdd:.0f})"


def mosquito_risk(db):
    gdd = get_cumulative_dd(db, "base_50")
    cur = db.cursor()
    cur.execute(
        """
        SELECT rainfall
        FROM weather_hourly
        ORDER BY timestamp DESC
        LIMIT 48
        """
    )
    rows = cur.fetchall()
    rain_events = sum(1 for r in rows if r["rainfall"] > 0)
    if gdd > 300 and rain_events > 5:
        return 3, "Warm temps + recent rainfall = high mosquito pressure"
    if gdd > 200 and rain_events > 2:
        return 2, "Moderate mosquito pressure"
    return 1, "Low mosquito activity"
