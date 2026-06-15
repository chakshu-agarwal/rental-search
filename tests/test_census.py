import json
from pathlib import Path

from rental_screener.pipeline.census import parse_census_response, load_census
from rental_screener.models import ZipData

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_census_response_extracts_fields():
    with open(FIXTURES / "census_response_sample.json") as f:
        raw = json.load(f)

    records = parse_census_response(raw, vintage="2024")
    assert len(records) == 2

    r = records[0]
    assert r["zip_code"] == "44105"
    assert r["population"] == 25000
    assert r["median_income"] == 35000
    assert r["median_rent"] == 900
    assert r["median_home_value"] == 85000
    assert r["total_housing_units"] == 12000
    assert r["vacant_units"] == 1200
    assert r["census_vintage"] == "2024"


def test_parse_census_response_handles_negative_values():
    raw = [
        ["NAME", "B01003_001E", "B19013_001E", "B25064_001E", "B25077_001E", "B25002_001E", "B25002_003E", "B25003_002E", "B25003_003E", "B25024_001E", "B25024_003E", "B25024_002E", "state", "zip code tabulation area"],
        ["ZCTA5 99999", "500", "-666666666", "-666666666", "-666666666", "200", "50", "100", "50", "180", "0", "0", "02", "99999"],
    ]
    records = parse_census_response(raw, vintage="2024")
    assert records[0]["median_income"] is None
    assert records[0]["median_rent"] is None
    assert records[0]["population"] == 500


def test_load_census_upserts_into_zip_data(db_session):
    db_session.add(ZipData(zip_code="44105", state="OH", zillow_rent=1070))
    db_session.commit()

    with open(FIXTURES / "census_response_sample.json") as f:
        raw = json.load(f)

    records = parse_census_response(raw, vintage="2024")
    stats = load_census(db_session, records)

    assert stats["records_processed"] == 2

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    assert cleveland.population == 25000
    assert cleveland.median_income == 35000
    assert cleveland.zillow_rent == 1070  # Preserved from Zillow


def test_load_census_computes_vacancy_rate(db_session):
    with open(FIXTURES / "census_response_sample.json") as f:
        raw = json.load(f)

    records = parse_census_response(raw, vintage="2024")
    load_census(db_session, records)

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    expected = (1200 / 12000) * 100  # 10.0%
    assert abs(cleveland.vacancy_rate - expected) < 0.01
