from pathlib import Path

from rental_screener.pipeline.zillow import parse_zillow_csv, load_zillow
from rental_screener.models import ZipData

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_zillow_csv_extracts_latest_month():
    result = parse_zillow_csv(FIXTURES / "zillow_zori_sample.csv")
    assert "44105" in result
    assert result["44105"]["value"] == 1070.0
    assert result["44105"]["month"] == "2024-12-31"
    assert result["44105"]["state"] == "OH"
    assert result["44105"]["city"] == "Cleveland"


def test_parse_zillow_csv_skips_nan_latest():
    result = parse_zillow_csv(FIXTURES / "zillow_zhvi_sample.csv")
    assert result["78701"]["value"] == 455000


def test_load_zillow_creates_zip_data_rows(db_session):
    stats = load_zillow(
        db_session,
        zori_path=FIXTURES / "zillow_zori_sample.csv",
        zhvi_path=FIXTURES / "zillow_zhvi_sample.csv",
    )

    assert stats["records_processed"] == 3

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    assert cleveland.zillow_rent == 1070.0
    assert cleveland.zillow_home_value == 87000
    assert cleveland.state == "OH"
    assert cleveland.city == "Cleveland"
    assert cleveland.zillow_month == "2024-12-31"


def test_load_zillow_computes_rent_to_price(db_session):
    load_zillow(
        db_session,
        zori_path=FIXTURES / "zillow_zori_sample.csv",
        zhvi_path=FIXTURES / "zillow_zhvi_sample.csv",
    )

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    # Monthly rent-to-price ratio: (rent / value) * 100
    # Cleveland: 1070 / 87000 * 100 = 1.23%
    expected_rtp = (1070.0 / 87000) * 100
    assert abs(cleveland.rent_to_price_ratio - expected_rtp) < 0.01


def test_load_zillow_is_idempotent(db_session):
    load_zillow(db_session, FIXTURES / "zillow_zori_sample.csv", FIXTURES / "zillow_zhvi_sample.csv")
    load_zillow(db_session, FIXTURES / "zillow_zori_sample.csv", FIXTURES / "zillow_zhvi_sample.csv")

    count = db_session.query(ZipData).count()
    assert count == 3
