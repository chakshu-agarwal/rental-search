from pathlib import Path

from rental_screener.pipeline.bls import parse_bls_csv, load_bls
from rental_screener.models import ZipData, ZipCounty

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_bls_csv_filters_correctly():
    records = parse_bls_csv(FIXTURES / "bls_qcew_sample.csv")
    assert len(records) == 4
    assert all(r["industry_code"] == "10" for r in records)


def test_parse_bls_csv_extracts_job_growth():
    records = parse_bls_csv(FIXTURES / "bls_qcew_sample.csv")
    cuyahoga = [r for r in records if r["county_fips"] == "39035"]
    assert len(cuyahoga) == 1
    assert cuyahoga[0]["job_growth_pct"] == 2.5


def test_load_bls_maps_county_to_zips(db_session):
    db_session.add(ZipCounty(zip_code="44105", county_fips="39035", is_primary=True))
    db_session.add(ZipData(zip_code="44105", state="OH"))
    db_session.commit()

    records = parse_bls_csv(FIXTURES / "bls_qcew_sample.csv")
    stats = load_bls(db_session, records)

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    assert cleveland.job_growth_pct == 2.5
    assert stats["records_processed"] >= 1


def test_load_bls_uses_primary_county_only(db_session):
    db_session.add(ZipCounty(zip_code="44105", county_fips="39035", is_primary=True))
    db_session.add(ZipCounty(zip_code="44105", county_fips="39085", is_primary=False))
    db_session.add(ZipData(zip_code="44105", state="OH"))
    db_session.commit()

    records = parse_bls_csv(FIXTURES / "bls_qcew_sample.csv")
    load_bls(db_session, records)

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    assert cleveland.job_growth_pct == 2.5
