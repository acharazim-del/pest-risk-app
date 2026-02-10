def brown_patch_risk(db):
    cur = db.cursor()
    cur.execute(
        """
        SELECT temp, rh
        FROM weather_hourly
        ORDER BY timestamp DESC
        LIMIT 24
        """
    )
    rows = cur.fetchall()
    warm_humid_nights = sum(1 for r in rows if r["temp"] > 65 and r["rh"] > 90)
    if warm_humid_nights >= 2:
        return 3, "Warm, humid nights >65°F and RH>90%"
    if warm_humid_nights == 1:
        return 2, "Single warm, humid night"
    return 1, "Conditions not strongly favorable"


def anthracnose_risk(db):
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
    cool_wet_hours = sum(
        1 for r in rows if 50 <= r["temp"] <= 68 and r["rh"] > 90
    )
    if cool_wet_hours > 12:
        return 3, "Extended cool, wet period"
    if cool_wet_hours > 6:
        return 2, "Moderate cool, wet period"
    return 1, "Low infection pressure"
