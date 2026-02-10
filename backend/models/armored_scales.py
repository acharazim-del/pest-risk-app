from .degree_days import get_cumulative_dd


def armored_scale_crawler_risk(db):
    gdd = get_cumulative_dd(db, "base_50")
    if 400 <= gdd <= 800:
        return 3, f"Crawler window likely (GDD={gdd:.0f})"
    if 300 <= gdd < 400 or 800 < gdd <= 900:
        return 2, f"Approaching crawler window (GDD={gdd:.0f})"
    return 1, f"Outside crawler window (GDD={gdd:.0f})"
