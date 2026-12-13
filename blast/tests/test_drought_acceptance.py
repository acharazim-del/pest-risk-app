"""
Tests for the drought-legacy acceptance test itself (tools/drought_acceptance.py).

The acceptance test is the yardstick for Pieces 2-4 of docs/drought_scoring_review.md, so it must
be shown to (a) fail a model that flags everything, (b) pass a model that flags the right things,
and (c) feed the production model the same data the app does.

Run from blast/:  python3 -m pytest tests -q
"""
import os
import sys

import pytest

BLAST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(BLAST_DIR, "tools"))
sys.path.insert(0, BLAST_DIR)

import drought_acceptance as da  # noqa: E402

# A small panel keeps the tests fast: every field-case species plus a spread of others.
PANEL = ["Arborvitae", "Rhododendron", "Sugar Maple", "White Oak", "Red Maple",
         "Northern Red Oak", "Pitch Pine", "Holly", "Boxwood", "Eastern Hemlock"]
SENSITIVE = {"Arborvitae", "Rhododendron"}


@pytest.fixture(scope="module")
def env():
    config = da.load_config()
    location = config["locations"]["hamden"]
    rows = da.load_fixture(os.path.join(BLAST_DIR, location["fixture"]))
    return config, location, rows, da.load_traits()


def _by_name(checks):
    return {c.name: c for c in checks}


def test_fixture_rows_match_production_format(env):
    _, _, rows, _ = env
    assert rows[0]["date"] == "1991-01-01" and rows[-1]["date"] == "2025-11-30"
    assert set(rows[0]) == {"date", "tmax", "tmin", "precip", "et0",
                            "soil_moisture_surface", "soil_moisture_root"}
    dates = [r["date"] for r in rows]
    assert dates == sorted(dates) and len(dates) == len(set(dates))


def test_year_groups_split_drought_and_quiet_years(env):
    _, location, _, _ = env
    affected, quiet = da.year_groups(list(range(2006, 2026)), location)
    assert affected == [2016, 2017, 2020, 2021, 2022, 2023, 2024, 2025]
    assert quiet == [2006, 2007, 2008, 2009, 2010, 2011, 2012, 2013, 2014, 2019]
    assert 2015 not in affected + quiet          # ambiguous onset year is excluded from both
    assert not set(affected) & set(quiet)


def test_every_case_species_and_site_exists(env):
    config, _, _, traits = env
    for c in config["field_cases"] + config["comparison_cases"]:
        assert c["species"] in traits, c["id"]
        assert c["soil"] in da.SOILS, c["id"]
    for c in config["field_cases"]:
        assert c["site"] in config["site_contexts"] and c["expect"] in ("flagged", "not_flagged")
    for c in config["comparison_cases"]:
        assert c["worse_site"] in config["site_contexts"] and c["better_site"] in config["site_contexts"]


def test_model_that_flags_everything_fails(env):
    config, location, rows, traits = env

    def always(rows, date, tr, soil, ctx, dbh):
        return da.Assessment(flag=True, score=10.0)

    results = da.run(always, rows, config, traits, species=PANEL)
    checks = da.evaluate(results, config, location)
    c = _by_name(checks)
    assert not c["base_rate"].passed
    assert not c["drought_years"].passed
    assert not c["fall2024_sugar_maple"].passed and not c["fall2024_white_oak"].passed
    assert not all(x.passed for x in checks if x.gating)
    # Its "arborvitae flagged" pass must be reported as hollow, not as evidence.
    assert "fall2024_arborvitae" in da.hollow_passes(checks, config, results)


def test_model_that_flags_nothing_fails(env):
    config, location, rows, traits = env

    def never(rows, date, tr, soil, ctx, dbh):
        return da.Assessment(flag=False, score=0.0)

    checks = _by_name(da.evaluate(da.run(never, rows, config, traits, species=PANEL), config, location))
    assert not checks["base_rate"].passed
    assert not checks["fall2024_arborvitae"].passed and not checks["fall2024_rhododendron"].passed
    assert not checks["fall2024_arborvitae_woods_edge"].passed


def test_model_with_the_right_behaviour_passes(env):
    """An oracle: flags only drought and post-drought years, always for shallow-rooted sensitive
    evergreens, otherwise only on droughty sand; woods-edge sites score worse. Proves the gates can pass."""
    config, location, rows, traits = env
    affected, _ = da.year_groups(list(da.DEFAULT_YEARS), location)

    def oracle(rows, date, tr, soil, ctx, dbh):
        year = int(date[:4])
        flag = year in affected and (tr["common_name"] in SENSITIVE or soil.aws_0_100 < 8)
        score = float(flag) + (1.0 if ctx.canopy_position == "suppressed" else 0.0)
        return da.Assessment(flag=flag, score=score)

    results = da.run(oracle, rows, config, traits, species=PANEL)
    checks = da.evaluate(results, config, location)
    failed = [c.name for c in checks if c.gating and not c.passed]
    assert failed == []
    assert da.hollow_passes(checks, config, results) == []
    assert 0.10 <= da._rate(results["panel"]) <= 0.20


def test_current_model_runs_on_real_data_as_the_app_feeds_it(env):
    """Smoke test of the production adapter: same 5-year window rule as weather_service, real fixture."""
    config, _, rows, traits = env
    a = da.current_model(rows, "2024-11-30", traits["Arborvitae"], da.SOILS["wd_loam"],
                         da.context_for("open", config), da.DEFAULT_DBH)
    assert isinstance(a.flag, bool) and 0.0 <= a.score <= 10.0 and "chronic debt" in a.note
    # The model must see weather: an empty window would score 0 debt.
    assert a.score > 0
