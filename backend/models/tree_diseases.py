def scab_risk(db):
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
    wet_hours = sum(
        1 for r in rows if r["rh"] > 90 and 50 <= r["temp"] <= 68
    )
    if wet_hours > 12:
        return 3, "Extended cool, wet infection period"
    if wet_hours > 6:
        return 2, "Moderate infection period"
    return 1, "Low scab pressure"


def rust_risk(db):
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
    wet_hours = sum(
        1 for r in rows if r["rh"] > 90 and 45 <= r["temp"] <= 70
    )
    if wet_hours > 10:
        return 3, "Rust infection period likely"
    if wet_hours > 5:
        return 2, "Moderate rust pressure"
    return 1, "Low rust pressure"


def powdery_mildew_risk(db):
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
    favorable_hours = sum(
        1 for r in rows if 68 <= r["temp"] <= 82 and r["rh"] > 70
    )
    if favorable_hours > 20:
        return 3, "Strong powdery mildew conditions"
    if favorable_hours > 10:
        return 2, "Moderate powdery mildew pressure"
    return 1, "Low powdery mildew pressure"
