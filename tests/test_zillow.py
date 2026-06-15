from pathlib import Path

from rental_screener.pipeline.zillow import parse_zillow_csv, parse_zillow_zhvi_with_history, load_zillow, _compute_appreciation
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


def test_parse_zhvi_extracts_historical_values():
    """parse_zillow_zhvi_with_history returns latest + 5yr/10yr lookback values."""
    result = parse_zillow_zhvi_with_history(FIXTURES / "zillow_zhvi_sample.csv")
    assert "44105" in result

    cleveland = result["44105"]
    assert cleveland["value"] == 87000  # Latest
    assert cleveland["value_5yr_ago"] == 65000  # 2019-12-31
    assert cleveland["value_10yr_ago"] == 55000  # 2014-12-31


def test_compute_appreciation():
    # Cleveland: 55000 -> 87000 over 10 years
    result = _compute_appreciation(87000, 55000, 10)
    # (87000/55000)^(1/10) - 1 = ~4.69%
    assert result is not None
    assert abs(result - 4.69) < 0.1

    # 5 year: 65000 -> 87000
    result_5yr = _compute_appreciation(87000, 65000, 5)
    # (87000/65000)^(1/5) - 1 = ~6.0%
    assert result_5yr is not None
    assert abs(result_5yr - 6.0) < 0.1

    # None inputs
    assert _compute_appreciation(None, 65000, 5) is None
    assert _compute_appreciation(87000, None, 5) is None
    assert _compute_appreciation(87000, 0, 5) is None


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
    expected_rtp = (1070.0 / 87000) * 100
    assert abs(cleveland.rent_to_price_ratio - expected_rtp) < 0.01


def test_load_zillow_computes_appreciation(db_session):
    """load_zillow sets appreciation_5yr and appreciation_10yr from ZHVI history."""
    load_zillow(
        db_session,
        zori_path=FIXTURES / "zillow_zori_sample.csv",
        zhvi_path=FIXTURES / "zillow_zhvi_sample.csv",
    )

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    assert cleveland.zhvi_5yr_ago == 65000
    assert cleveland.zhvi_10yr_ago == 55000
    assert cleveland.appreciation_5yr is not None
    assert cleveland.appreciation_10yr is not None
    assert abs(cleveland.appreciation_10yr - 4.69) < 0.1


def test_load_zillow_is_idempotent(db_session):
    load_zillow(db_session, FIXTURES / "zillow_zori_sample.csv", FIXTURES / "zillow_zhvi_sample.csv")
    load_zillow(db_session, FIXTURES / "zillow_zori_sample.csv", FIXTURES / "zillow_zhvi_sample.csv")

    count = db_session.query(ZipData).count()
    assert count == 3
