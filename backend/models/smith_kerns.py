import math
from typing import Tuple, Optional


def smith_kerns_probability(mean_temp: float, mean_rh: float) -> float:
    b0 = -10.0
    b1 = 0.1
    b2 = 0.05
    z = b0 + b1 * mean_rh + b2 * mean_temp
    return 1.0 / (1.0 + math.exp(-z)) * 100.0


def _get_5day_means(db) -> Tuple[Optional[float], Optional[float]]:
    cur = db.cursor()
    cur.execute(
        """
        SELECT temp, rh
        FROM weather_hourly
        ORDER BY timestamp DESC
        LIMIT 120
        """
    )
    rows = cur.fetchall()
    if not rows:
        return None, None
    temps = [row["temp"] for row in rows]
    rhs = [row["rh"] for row in rows]
    return sum(temps) / len(temps), sum(rhs) / len(rhs)


def dollar_spot_risk(db):
    mean_temp, mean_rh = _get_5day_means(db)
    if mean_temp is None or mean_rh is None:
        return 0, "Insufficient weather data"
    probability = smith_kerns_probability(mean_temp, mean_rh)
    if probability < 10:
        risk = 0
    elif probability < 20:
        risk = 1
    elif probability < 30:
        risk = 2
    else:
        risk = 3
    reason = (
        f"Smith–Kerns probability = {probability:.1f}% "
        f"(T={mean_temp:.1f}°F, RH={mean_rh:.1f}%)"
    )
    return risk, reason
