from sqlalchemy import inspect

from rental_screener.db import Base
from rental_screener.models import ZipData, HudFmr, ZipCounty, StateRegulation, PipelineRun


def test_all_tables_created(db_session):
    inspector = inspect(db_session.bind)
    tables = set(inspector.get_table_names())
    assert tables == {"zip_data", "hud_fmr", "zip_county", "state_regulation", "pipeline_runs", "redfin_property_types"}


def test_zip_data_columns(db_session):
    inspector = inspect(db_session.bind)
    columns = {col["name"] for col in inspector.get_columns("zip_data")}
    required = {
        "zip_code", "state", "city", "county_fips",
        "population", "population_prev", "median_income", "median_rent",
        "median_home_value", "total_housing_units", "vacant_units",
        "owner_occupied", "renter_occupied", "units_2_to_4", "total_structures",
        "zillow_rent", "zillow_home_value", "job_growth_pct",
        "insurance_annual", "property_tax_rate",
        "redfin_sale_price", "redfin_list_price", "redfin_dom",
        "redfin_inventory", "redfin_months_supply", "redfin_sale_to_list",
        "redfin_homes_sold", "redfin_period",
        "vacant_for_rent", "rental_vacancy_rate", "price_source",
        "vacancy_rate", "rent_to_price_ratio",
        "rent_to_income_pct", "population_growth_pct", "operating_cost_pct",
        "small_mf_pct", "zhvi_5yr_ago", "zhvi_10yr_ago",
        "appreciation_5yr", "appreciation_10yr",
        "data_updated_at", "census_vintage", "zillow_month",
    }
    assert required.issubset(columns), f"Missing columns: {required - columns}"


def test_insert_and_query_zip_data(db_session):
    from rental_screener.models import ZipData
    row = ZipData(zip_code="44105", state="OH", city="Cleveland")
    db_session.add(row)
    db_session.commit()
    result = db_session.query(ZipData).filter_by(zip_code="44105").one()
    assert result.state == "OH"
    assert result.city == "Cleveland"


def test_hud_fmr_composite_key(db_session):
    from rental_screener.models import HudFmr
    row = HudFmr(zip_code="44105", fiscal_year=2025, br0=800, br1=900, br2=1100, br3=1400, br4=1600)
    db_session.add(row)
    db_session.commit()
    result = db_session.query(HudFmr).filter_by(zip_code="44105", fiscal_year=2025).one()
    assert result.br2 == 1100


def test_zip_county_composite_key(db_session):
    from rental_screener.models import ZipCounty
    row = ZipCounty(zip_code="44105", county_fips="39035", is_primary=True)
    db_session.add(row)
    db_session.commit()
    result = db_session.query(ZipCounty).filter_by(zip_code="44105").one()
    assert result.county_fips == "39035"
    assert result.is_primary is True
