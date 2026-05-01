from rental_screener.pipeline.merge import compute_derived_ratios
from rental_screener.models import ZipData


def test_rent_to_income_pct(db_session):
    db_session.add(ZipData(
        zip_code="44105", state="OH",
        zillow_rent=1070, median_income=35000,
    ))
    db_session.commit()

    compute_derived_ratios(db_session)

    row = db_session.query(ZipData).filter_by(zip_code="44105").one()
    expected = (1070 * 12 / 35000) * 100
    assert abs(row.rent_to_income_pct - expected) < 0.01


def test_rent_to_income_falls_back_to_census(db_session):
    db_session.add(ZipData(
        zip_code="99999", state="AK",
        zillow_rent=None, median_rent=900, median_income=50000,
    ))
    db_session.commit()

    compute_derived_ratios(db_session)

    row = db_session.query(ZipData).filter_by(zip_code="99999").one()
    expected = (900 * 12 / 50000) * 100
    assert abs(row.rent_to_income_pct - expected) < 0.01


def test_population_growth_pct(db_session):
    db_session.add(ZipData(
        zip_code="78701", state="TX",
        population=30000, population_prev=28000,
    ))
    db_session.commit()

    compute_derived_ratios(db_session)

    row = db_session.query(ZipData).filter_by(zip_code="78701").one()
    expected = (30000 - 28000) / 28000 * 100
    assert abs(row.population_growth_pct - expected) < 0.01


def test_operating_cost_pct(db_session):
    db_session.add(ZipData(
        zip_code="44105", state="OH",
        zillow_rent=1070, zillow_home_value=87000,
        insurance_annual=1200,
    ))
    db_session.commit()

    compute_derived_ratios(db_session)

    row = db_session.query(ZipData).filter_by(zip_code="44105").one()
    annual_rent = 1070 * 12
    tax = 87000 * 0.01
    maintenance = 87000 * 0.01
    insurance = 1200
    expected = (tax + insurance + maintenance) / annual_rent * 100
    assert abs(row.operating_cost_pct - expected) < 0.1


def test_missing_data_leaves_none(db_session):
    db_session.add(ZipData(zip_code="00001", state="XX"))
    db_session.commit()

    compute_derived_ratios(db_session)

    row = db_session.query(ZipData).filter_by(zip_code="00001").one()
    assert row.rent_to_income_pct is None
    assert row.population_growth_pct is None
    assert row.operating_cost_pct is None
