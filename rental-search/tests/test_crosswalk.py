from pathlib import Path

from rental_screener.pipeline.crosswalk import parse_crosswalk, load_crosswalk
from rental_screener.models import ZipCounty

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_crosswalk_returns_records():
    records = parse_crosswalk(FIXTURES / "crosswalk_sample.txt")
    assert len(records) == 4
    assert records[0]["zip_code"] == "44105"
    assert records[0]["county_fips"] == "39035"


def test_parse_crosswalk_assigns_primary_by_area():
    records = parse_crosswalk(FIXTURES / "crosswalk_sample.txt")
    r44105 = [r for r in records if r["zip_code"] == "44105"]
    primary = [r for r in r44105 if r["is_primary"]]
    assert len(primary) == 1
    assert primary[0]["county_fips"] == "39035"


def test_load_crosswalk_stores_to_db(db_session):
    stats = load_crosswalk(db_session, FIXTURES / "crosswalk_sample.txt")
    assert stats["records_processed"] == 4

    rows = db_session.query(ZipCounty).all()
    assert len(rows) == 4

    primary_44105 = (
        db_session.query(ZipCounty)
        .filter_by(zip_code="44105", is_primary=True)
        .one()
    )
    assert primary_44105.county_fips == "39035"


def test_load_crosswalk_is_idempotent(db_session):
    load_crosswalk(db_session, FIXTURES / "crosswalk_sample.txt")
    load_crosswalk(db_session, FIXTURES / "crosswalk_sample.txt")

    rows = db_session.query(ZipCounty).all()
    assert len(rows) == 4
