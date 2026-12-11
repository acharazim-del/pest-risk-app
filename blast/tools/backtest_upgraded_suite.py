"""
Backtest & verification harness for upgraded B.L.A.S.T. models across
historical Connecticut seasons (East Hampton / Hamden CT).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.app import app
from src.data_models import ContextFactors, Location, Tree
from src.database import init_db
from src.risk_engine import RiskEngine
from src.soil_service import SoilService
from src.weather_service import WeatherService

LAT, LON = 41.575, -72.449  # East Hampton, CT

TARGET_PESTS = [
    "winter_moth",
    "spongy_moth",
    "bagworm",
    "prunicola_scale",
    "magnolia_scale",
    "cottony_maple_leaf_scale",
    "japanese_maple_scale",
    "hemlock_woolly_adelgid",
    "spruce_spider_mite",
    "beech_leaf_disease",
    "beech_bark_disease",
    "red_thread",
    "dollar_spot",
    "brown_patch",
    "summer_patch",
    "apple_scab",
    "boxwood_blight",
    "chinch_bug",
    "white_grub",
    "tick",
    "mosquito",
]


def run_tree_stress_backtest():
    print("=== 1. MULTI-YEAR COMPOUNDING ROOT STRESS & SITE/LIDAR TEST (East Hampton, CT) ===")
    ws = WeatherService()
    ss = SoilService()
    re = RiskEngine()

    # Pick a benign wet/mild spring date (2025-05-15) after 2022 drought, 2023 saturation, Fall 2024 drought
    env = ws.fetch_weather(LAT, LON, target_date="2025-05-15")
    soil = ss.fetch_soil_data(LAT, LON)
    env.soil = soil
    print(f"Soil: {soil.map_unit_name} | {soil.details}")
    print(f"Weather 2025-05-15: 60d precip={env.recent_precipitation}\", ET0={env.et0_60d}\", P-ET0={env.water_balance_60d:+.2f}\", SM_root={env.soil_moisture_root}")

    scenarios = [
        ("Sugar Maple (Full Sun, Open-Grown, Ridge)", "Sugar Maple", 24, 65, 45, 3, ContextFactors(1, 0, 1, sun_exposure="full_sun", canopy_position="open_grown", topo_position="ridge", lidar_sun_hours_season=8.2)),
        ("Sugar Maple (Part Shade, Codominant, Slope)", "Sugar Maple", 24, 65, 45, 3, ContextFactors(0, 0, 0, sun_exposure="part_shade", canopy_position="codominant", topo_position="slope", lidar_sun_hours_season=4.5)),
        ("White Oak (Deep Shade, Suppressed)", "White Oak", 16, 50, 30, 3, ContextFactors(0, 0, 0, sun_exposure="deep_shade", canopy_position="suppressed", topo_position="flat", lidar_sun_hours_season=2.1)),
        ("American Beech (Part Shade, Depression)", "American Beech", 28, 70, 50, 3, ContextFactors(0, 1, 1, sun_exposure="part_shade", canopy_position="dominant", topo_position="depression", lidar_sun_hours_season=5.0)),
    ]

    for label, sp, dbh, h, spr, cond, ctx in scenarios:
        tree = Tree(sp, dbh, h, spr, cond, Location(LAT, LON), ctx)
        res = re.calculate_risk(tree, env)
        print(f"\n--- {label} ---")
        print(
            f"  Overall: {res.risk_level} ({res.aggregated_risk_score}/10) | "
            f"Root/Moisture={res.drought_susceptibility} | Reserve={res.root_reserve_pct}% "
            f"(Chronic Debt={res.chronic_root_debt_score}/10) | Soil={res.soil_risk_score} | "
            f"Struct={res.structural_risk} | Pest={res.pest_risk_score}"
        )
        print(f"  5-Yr Major Events ({len(res.recent_droughts)}): " + " ; ".join(res.recent_droughts[:4]))
        if res.site_context_notes:
            print(f"  Site/LiDAR Notes: " + " | ".join(res.site_context_notes[:3]))


def run_seasonal_pest_backtests():
    print("\n=== 2. SEASONAL PEST & DISEASE BACKTEST (5 CT DATES VIA FLASK API) ===")
    client = app.test_client()
    dates = [
        ("2025-02-15", "Mid-Winter"),
        ("2025-05-15", "Cool Wet Spring"),
        ("2025-06-20", "Early Summer / Crawler Peak"),
        ("2024-07-20", "Hot Humid Mid-Summer"),
        ("2024-09-05", "Late Summer / Fall Transition"),
    ]

    for d_str, label in dates:
        resp = client.get(f"/api/pest-models?location={LAT},{LON}&date={d_str}")
        assert resp.status_code == 200, f"API error on {d_str}: {resp.data}"
        pests = {p["id"]: p for p in resp.get_json()["pests"]}
        gdd50 = pests["bagworm"]["current_assessment"]["gdd"]
        print(f"\n--- {d_str} ({label}) | YTD Sine GDD50 = {gdd50} ---")
        for pid in TARGET_PESTS:
            p = pests[pid]
            a = p["current_assessment"]
            lvl_str = {0: "NODATA", 1: "LOW   ", 2: "MOD   ", 3: "HIGH  "}.get(a["risk"], "?")
            print(f"  {pid:24s} [{lvl_str}] {a['message']}")


def run_flask_smoke_tests():
    print("\n=== 3. FLASK ENDPOINT SMOKE TESTS ===")
    client = app.test_client()
    for path in ["/", "/pest-dashboard"]:
        r = client.get(path)
        assert r.status_code == 200, f"{path} returned {r.status_code}"
        print(f"  GET {path} -> {r.status_code} ({len(r.data)} bytes)")

    r = client.post(
        "/api/assess",
        json={
            "species": "White Oak",
            "dbh": 22,
            "height": 65,
            "spread": 45,
            "condition": 4,
            "lat": LAT,
            "lon": LON,
            "date": "2025-05-15",
            "roadway": 1,
            "structure": 1,
            "roots": 1,
            "sun_exposure": "full_sun",
            "canopy_position": "dominant",
            "topo_position": "ridge",
            "lidar_sun_hours_season": 7.8,
        },
    )
    assert r.status_code == 200, f"/api/assess returned {r.status_code}: {r.data}"
    body = r.get_json()
    print(
        f"  POST /api/assess -> 200 | risk={body['assessment']['risk_level']} "
        f"({body['assessment']['aggregated_risk_score']}/10), "
        f"reserve={body['assessment']['root_reserve_pct']}%, "
        f"events={len(body['assessment']['multi_year_events'])}"
    )


if __name__ == "__main__":
    init_db()
    run_tree_stress_backtest()
    run_seasonal_pest_backtests()
    run_flask_smoke_tests()
    print("\nALL BACKTESTS & SMOKE TESTS PASSED!")
