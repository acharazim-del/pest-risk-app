from __future__ import annotations

import datetime as dt


def calc_degree_day_simple(tmax: float, tmin: float, base: float) -> float:
    avg = (tmax + tmin) / 2.0
    return max(0.0, avg - base)


def update_daily_degree_days(db) -> None:
    cur = db.cursor()
    cur.execute(
        """
        SELECT substr(timestamp, 1, 10) AS date,
               MAX(temp) AS tmax,
               MIN(temp) AS tmin
        FROM weather_hourly
        GROUP BY date
        """
    )
    rows = cur.fetchall()
    for row in rows:
        date = row["date"]
        tmax = row["tmax"]
        tmin = row["tmin"]
        base_50 = calc_degree_day_simple(tmax, tmin, 50)
        base_55 = calc_degree_day_simple(tmax, tmin, 55)
        base_32 = calc_degree_day_simple(tmax, tmin, 32)
        cur.execute(
            """
            INSERT INTO degree_days (date, base_50, base_55, base_32)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                base_50 = excluded.base_50,
                base_55 = excluded.base_55,
                base_32 = excluded.base_32
            """,
            (date, base_50, base_55, base_32),
        )
    db.commit()


def get_cumulative_dd(db, column: str) -> float:
    cur = db.cursor()
    cur.execute(f"SELECT SUM({column}) AS total FROM degree_days")
    row = cur.fetchone()
    return row["total"] or 0.0
