from .degree_days import get_cumulative_dd


def spruce_spider_mite_risk(db):
    gdd = get_cumulative_dd(db, "base_50")
    if 7 <= gdd <= 121 or 192 <= gdd <= 363:
        return 2, f"Within spruce spider mite activity window (GDD={gdd:.0f})"
    return 1, f"Outside main activity windows (GDD={gdd:.0f})"
