from __future__ import annotations

import datetime as dt

from models.degree_days import update_daily_degree_days
from models.smith_kerns import dollar_spot_risk
from models.rule_based_diseases import brown_patch_risk, anthracnose_risk
from models.spruce_spider_mite import spruce_spider_mite_risk
from models.armored_scales import armored_scale_crawler_risk
from models.insects import (
    cutworm_risk,
    armyworm_risk,
    chinch_bug_risk,
    ataenius_risk,
    white_grub_risk,
)
from models.ticks_mosquitoes import tick_risk, mosquito_risk
from models.tree_diseases import scab_risk, rust_risk, powdery_mildew_risk
from models.boxwood_blight import boxwood_blight_risk


PESTS = [
    ("Dollar Spot", dollar_spot_risk),
    ("Brown Patch", brown_patch_risk),
    ("Anthracnose", anthracnose_risk),
    ("Spruce Spider Mite", spruce_spider_mite_risk),
    ("Armored Scale Crawlers", armored_scale_crawler_risk),
    ("Cutworms", cutworm_risk),
    ("Armyworms", armyworm_risk),
    ("Chinch Bugs", chinch_bug_risk),
    ("Black Turfgrass Ataenius", ataenius_risk),
    ("White Grubs", white_grub_risk),
    ("Ticks", tick_risk),
    ("Mosquitoes", mosquito_risk),
    ("Scab", scab_risk),
    ("Rust", rust_risk),
    ("Powdery Mildew", powdery_mildew_risk),
    ("Boxwood Blight", boxwood_blight_risk),
]


def run_all_models(db) -> None:
    update_daily_degree_days(db)
    now = dt.datetime.utcnow().isoformat()
    cur = db.cursor()
    for pest_name, fn in PESTS:
        risk, reason = fn(db)
        cur.execute(
            """
            INSERT INTO pest_status (pest_name, risk_level, reason, last_updated)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(pest_name) DO UPDATE SET
                risk_level = excluded.risk_level,
                reason = excluded.reason,
                last_updated = excluded.last_updated
            """,
            (pest_name, risk, reason, now),
        )
    db.commit()


def get_all_pest_status(db):
    cur = db.cursor()
    cur.execute("SELECT * FROM pest_status ORDER BY pest_name")
    rows = cur.fetchall()
    return [dict(row) for row in rows]


def get_pest_status(db, pest_name: str):
    cur = db.cursor()
    cur.execute("SELECT * FROM pest_status WHERE pest_name = ?", (pest_name,))
    row = cur.fetchone()
    return dict(row) if row else None
