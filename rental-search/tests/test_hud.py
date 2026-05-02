import json
from pathlib import Path

from rental_screener.pipeline.hud import parse_metro_response, parse_state_response, load_hud
from rental_screener.models import HudFmr

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_metro_response_extracts_bedroom_rents():
    """parse_metro_response extracts ZIP-level FMR from basicdata."""
    with open(FIXTURES / "hud_fmr_sample.json") as f:
        raw = json.load(f)

    records = parse_metro_response(raw)
    assert len(records) == 2

    r = records[0]
    assert r["zip_code"] == "44105"
    assert r["br0"] == 650
    assert r["br1"] == 750
    assert r["br2"] == 950
    assert r["br3"] == 1200
    assert r["br4"] == 1400
    assert r["fiscal_year"] == 2025


def test_parse_state_response_finds_small_area_metros():
    """parse_state_response identifies metros with smallarea_status."""
    raw = {
        "data": {
            "year": 2025,
            "metroareas": [
                {"metro_name": "Akron, OH MSA", "code": "METRO10420M10420", "smallarea_status": "1",
                 "Efficiency": 900, "One-Bedroom": 1000, "Two-Bedroom": 1200, "Three-Bedroom": 1500, "Four-Bedroom": 1700},
                {"metro_name": "Canton, OH MSA", "code": "METRO12060M12060", "smallarea_status": "0",
                 "Efficiency": 700, "One-Bedroom": 800, "Two-Bedroom": 1000, "Three-Bedroom": 1200, "Four-Bedroom": 1400},
            ],
            "counties": [
                {"county_name": "Summit County", "fips_code": "3915399999", "Efficiency": 850,
                 "One-Bedroom": 950, "Two-Bedroom": 1150, "Three-Bedroom": 1400, "Four-Bedroom": 1600},
            ],
        }
    }
    small_metros, county_records = parse_state_response(raw)
    assert len(small_metros) == 1
    assert small_metros[0]["code"] == "METRO10420M10420"
    assert len(county_records) == 1
    assert county_records[0]["county_fips"] == "39153"


def test_load_hud_stores_to_db(db_session):
    with open(FIXTURES / "hud_fmr_sample.json") as f:
        raw = json.load(f)

    records = parse_metro_response(raw)
    stats = load_hud(db_session, records)

    assert stats["records_processed"] == 2

    row = db_session.query(HudFmr).filter_by(zip_code="44105", fiscal_year=2025).one()
    assert row.br2 == 950


def test_load_hud_is_idempotent(db_session):
    with open(FIXTURES / "hud_fmr_sample.json") as f:
        raw = json.load(f)

    records = parse_metro_response(raw)
    load_hud(db_session, records)
    load_hud(db_session, records)

    count = db_session.query(HudFmr).count()
    assert count == 2
