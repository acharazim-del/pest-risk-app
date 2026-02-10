from .degree_days import get_cumulative_dd


def cutworm_risk(db):
    gdd = get_cumulative_dd(db, "base_50")
    if 300 <= gdd <= 900:
        return 3, f"Cutworm larval feeding window (GDD={gdd:.0f})"
    if 200 <= gdd < 300 or 900 < gdd <= 1100:
        return 2, f"Approaching cutworm activity (GDD={gdd:.0f})"
    return 1, f"Outside cutworm window (GDD={gdd:.0f})"


def armyworm_risk(db):
    gdd = get_cumulative_dd(db, "base_50")
    if 250 <= gdd <= 800:
        return 3, f"Armyworm larval activity likely (GDD={gdd:.0f})"
    if 150 <= gdd < 250 or 800 < gdd <= 1000:
        return 2, f"Armyworm activity possible (GDD={gdd:.0f})"
    return 1, f"Low armyworm pressure (GDD={gdd:.0f})"


def chinch_bug_risk(db):
    cur = db.cursor()
    cur.execute(
        """
        SELECT temp, rh, rainfall
        FROM weather_hourly
        ORDER BY timestamp DESC
        LIMIT 72
        """
    )
    rows = cur.fetchall()
    hot_dry_hours = sum(1 for r in rows if r["temp"] > 80 and r["rainfall"] == 0)
    if hot_dry_hours > 30:
        return 3, "Extended hot, dry period favors chinch bugs"
    if hot_dry_hours > 10:
        return 2, "Moderate stretch of hot, dry weather"
    return 1, "Low chinch bug pressure"


def ataenius_risk(db):
    gdd = get_cumulative_dd(db, "base_50")
    if 200 <= gdd <= 500:
        return 3, f"Ataenius adult flight & egg-laying window (GDD={gdd:.0f})"
    if 500 < gdd <= 900:
        return 2, f"Ataenius larvae developing (GDD={gdd:.0f})"
    return 1, f"Outside main ataenius window (GDD={gdd:.0f})"


def white_grub_risk(db):
    gdd = get_cumulative_dd(db, "base_50")
    if 900 <= gdd <= 1500:
        return 3, f"Young white grub feeding window (GDD={gdd:.0f})"
    if 700 <= gdd < 900 or 1500 < gdd <= 1800:
        return 2, f"Grub activity possible (GDD={gdd:.0f})"
    return 1, f"Low grub pressure (GDD={gdd:.0f})"
