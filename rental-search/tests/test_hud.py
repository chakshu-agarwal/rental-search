import json
from pathlib import Path

from rental_screener.pipeline.hud import parse_hud_response, load_hud
from rental_screener.models import HudFmr

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_hud_response_extracts_bedroom_rents():
    with open(FIXTURES / "hud_fmr_sample.json") as f:
        raw = json.load(f)

    records = parse_hud_response(raw)
    assert len(records) == 2

    r = records[0]
    assert r["zip_code"] == "44105"
    assert r["br0"] == 650
    assert r["br1"] == 750
    assert r["br2"] == 950
    assert r["br3"] == 1200
    assert r["br4"] == 1400
    assert r["smallarea_status"] is True
    assert r["fiscal_year"] == 2025


def test_load_hud_stores_to_db(db_session):
    with open(FIXTURES / "hud_fmr_sample.json") as f:
        raw = json.load(f)

    records = parse_hud_response(raw)
    stats = load_hud(db_session, records)

    assert stats["records_processed"] == 2

    row = db_session.query(HudFmr).filter_by(zip_code="44105", fiscal_year=2025).one()
    assert row.br2 == 950
    assert row.smallarea_status is True


def test_load_hud_is_idempotent(db_session):
    with open(FIXTURES / "hud_fmr_sample.json") as f:
        raw = json.load(f)

    records = parse_hud_response(raw)
    load_hud(db_session, records)
    load_hud(db_session, records)

    count = db_session.query(HudFmr).count()
    assert count == 2
