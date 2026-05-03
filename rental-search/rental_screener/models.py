from datetime import datetime
from sqlalchemy import Boolean, Float, Integer, String, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from rental_screener.db import Base


class ZipData(Base):
    __tablename__ = "zip_data"
    zip_code: Mapped[str] = mapped_column(String, primary_key=True)
    state: Mapped[str] = mapped_column(String, nullable=False)
    city: Mapped[str | None] = mapped_column(String, nullable=True)
    county_fips: Mapped[str | None] = mapped_column(String, nullable=True)
    population: Mapped[int | None] = mapped_column(Integer, nullable=True)
    population_prev: Mapped[int | None] = mapped_column(Integer, nullable=True)
    median_income: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_rent: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_home_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_housing_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vacant_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vacant_for_rent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    owner_occupied: Mapped[int | None] = mapped_column(Integer, nullable=True)
    renter_occupied: Mapped[int | None] = mapped_column(Integer, nullable=True)
    units_2_to_4: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_structures: Mapped[int | None] = mapped_column(Integer, nullable=True)
    zillow_rent: Mapped[float | None] = mapped_column(Float, nullable=True)
    zillow_home_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    job_growth_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    insurance_annual: Mapped[float | None] = mapped_column(Float, nullable=True)
    property_tax_rate: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Redfin fields (All Residential — drives scoring)
    redfin_sale_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    redfin_list_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    redfin_dom: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redfin_inventory: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redfin_months_supply: Mapped[float | None] = mapped_column(Float, nullable=True)
    redfin_sale_to_list: Mapped[float | None] = mapped_column(Float, nullable=True)
    redfin_homes_sold: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redfin_period: Mapped[str | None] = mapped_column(String, nullable=True)
    redfin_new_listings_yoy: Mapped[float | None] = mapped_column(Float, nullable=True)
    redfin_inventory_yoy: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Computed ratios
    vacancy_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    rental_vacancy_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    rent_to_price_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    rtp_source: Mapped[str | None] = mapped_column(String, nullable=True)  # "zillow" or "census"
    price_source: Mapped[str | None] = mapped_column(String, nullable=True)  # "redfin", "zillow", or "census"
    rent_to_income_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    population_growth_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    operating_cost_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    small_mf_pct: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Appreciation (computed from Zillow ZHVI time-series)
    zhvi_5yr_ago: Mapped[float | None] = mapped_column(Float, nullable=True)
    zhvi_10yr_ago: Mapped[float | None] = mapped_column(Float, nullable=True)
    appreciation_5yr: Mapped[float | None] = mapped_column(Float, nullable=True)
    appreciation_10yr: Mapped[float | None] = mapped_column(Float, nullable=True)

    data_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    census_vintage: Mapped[str | None] = mapped_column(String, nullable=True)
    zillow_month: Mapped[str | None] = mapped_column(String, nullable=True)


class RedfenPropertyType(Base):
    """Per-ZIP, per-property-type Redfin market data for detail view."""
    __tablename__ = "redfin_property_types"
    zip_code: Mapped[str] = mapped_column(String, primary_key=True)
    property_type: Mapped[str] = mapped_column(String, primary_key=True)  # SFR, MF_2_4, Townhouse, All_Residential
    median_sale_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_list_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_dom: Mapped[int | None] = mapped_column(Integer, nullable=True)
    homes_sold: Mapped[int | None] = mapped_column(Integer, nullable=True)
    appreciation_5yr: Mapped[float | None] = mapped_column(Float, nullable=True)
    appreciation_10yr: Mapped[float | None] = mapped_column(Float, nullable=True)
    period_end: Mapped[str | None] = mapped_column(String, nullable=True)


class HudFmr(Base):
    __tablename__ = "hud_fmr"
    zip_code: Mapped[str] = mapped_column(String, primary_key=True)
    fiscal_year: Mapped[int] = mapped_column(Integer, primary_key=True)
    br0: Mapped[float | None] = mapped_column(Float, nullable=True)
    br1: Mapped[float | None] = mapped_column(Float, nullable=True)
    br2: Mapped[float | None] = mapped_column(Float, nullable=True)
    br3: Mapped[float | None] = mapped_column(Float, nullable=True)
    br4: Mapped[float | None] = mapped_column(Float, nullable=True)
    smallarea_status: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class ZipCounty(Base):
    __tablename__ = "zip_county"
    zip_code: Mapped[str] = mapped_column(String, primary_key=True)
    county_fips: Mapped[str] = mapped_column(String, primary_key=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class StateRegulation(Base):
    __tablename__ = "state_regulation"
    state_code: Mapped[str] = mapped_column(String, primary_key=True)
    state_name: Mapped[str | None] = mapped_column(String, nullable=True)
    is_excluded: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str | None] = mapped_column(String, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    records_processed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str | None] = mapped_column(String, nullable=True)
