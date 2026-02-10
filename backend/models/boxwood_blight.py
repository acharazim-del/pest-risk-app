def boxwood_blight_risk(db):
    cur = db.cursor()
    cur.execute(
        """
        SELECT temp, rh
        FROM weather_hourly
        ORDER BY timestamp DESC
        LIMIT 48
        """
    )
    rows = cur.fetchall()
    infection_hours = sum(
        1 for r in rows if 60 <= r["temp"] <= 77 and r["rh"] > 90
    )
    if infection_hours > 12:
        return 3, "High boxwood blight infection risk"
    if infection_hours > 6:
        return 2, "Moderate infection risk"
    return 1, "Low infection risk"
