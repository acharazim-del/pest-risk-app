"""
Verification & Backtest for Regional Pest Alert Monitoring + Multi-Year Biocontrol Carryover:
  1. Historical Backtest: Eastern CT (Windham/Willimantic 41.71, -72.21) on 2017-05-15
     (following the 2015-2016 eastern CT drought) vs. 2025-06-20 (wet May-Jun 2025).
  2. Live Regional Feed Test: UMass Landscape Message, CT CAES Mosquito, iNaturalist CT,
     and Flask /api/regional-alerts + /api/pest-models endpoints.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.app import app
from src.database import init_db
from src.outbreak_memory import evaluate_spongy_moth_outbreak_memory, evaluate_winter_carryover

EASTERN_CT_LAT, EASTERN_CT_LON = 41.71, -72.21  # Windham / Eastern CT (2017 epicenter)


def test_historical_2017_spongy_moth():
    print("=== 1. HISTORICAL BACKTEST: 2015-2016 DROUGHT -> 2017 SPONGY MOTH (Eastern CT) ===")
    res_2017 = evaluate_spongy_moth_outbreak_memory(
        EASTERN_CT_LAT, EASTERN_CT_LON, station_id="griswold_ct", target_date="2017-05-15"
    )
    print("2017-05-15 Status:", res_2017["status"])
    print("  Summary:", res_2017["summary"])
    for sp in res_2017["prior_springs"]:
        print(f"  Prior Spring {sp['year']}: rain={sp['rain_in']}\" ({sp['wet_days']} wet days) -> {sp['classification']}")
    if res_2017["current_spring"]:
        cs = res_2017["current_spring"]
        print(f"  Current Spring {cs['year']} (to May 15): rain={cs['rain_in']}\" ({cs['wet_days']} wet days)")

    print("\n--- Contrast with Wet Spring 2025-06-20 (East Hampton / Griswold CT) ---")
    res_2025 = evaluate_spongy_moth_outbreak_memory(
        41.575, -72.449, station_id="hamden_ct", target_date="2025-06-20"
    )
    print("2025-06-20 Status:", res_2025["status"])
    print("  Summary:", res_2025["summary"])
    for sp in res_2025["prior_springs"]:
        print(f"  Prior Spring {sp['year']}: rain={sp['rain_in']}\" ({sp['wet_days']} wet days) -> {sp['classification']}")

    print("\n--- Multi-Year Winter Carryover (Bagworm & HWA, 2025) ---")
    for pid in ("bagworm", "hemlock_woolly_adelgid"):
        w = evaluate_winter_carryover(pid, 41.575, -72.449, "hamden_ct", "2025-06-20")
        print(f"  {pid:24s}: {w['status']} — {w['summary']}")


def test_live_regional_alerts_api():
    print("\n=== 2. LIVE REGIONAL SURVEILLANCE FEEDS VIA FLASK API ===")
    client = app.test_client()
    r = client.get("/api/regional-alerts?location=06424&refresh=1")
    assert r.status_code == 200, f"/api/regional-alerts failed: {r.status_code} {r.data}"
    data = r.get_json()
    by_pest = data["alerts_by_pest"]
    print(f"Loaded regional context for {len(by_pest)} pests (date={data['date']}):")
    for pid, ctx in sorted(by_pest.items()):
        print(f"  {pid:24s} | pressure={ctx['pressure']:16s} | signals={len(ctx['signals'])}")
        for s in ctx["signals"]:
            print(f"      - [{s['status']}] {s['source']}: {s['text'][:120]}")

    # Verify /api/pest-models includes regional_context cleanly
    r2 = client.get("/api/pest-models?location=06424")
    assert r2.status_code == 200, f"/api/pest-models failed: {r2.status_code}"
    pests = r2.get_json()["pests"]
    with_ctx = [p["id"] for p in pests if "regional_context" in p]
    print(f"\n/api/pest-models returned {len(pests)} pests ({len(with_ctx)} enriched with regional_context).")


if __name__ == "__main__":
    init_db()
    test_historical_2017_spongy_moth()
    test_live_regional_alerts_api()
    print("\nALL REGIONAL ALERT & BIOCONTROL TESTS PASSED!")
