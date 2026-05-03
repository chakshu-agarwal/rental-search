import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from rental_screener.db import Base
from rental_screener.app import app, get_db
from rental_screener.models import ZipData, HudFmr, StateRegulation


@pytest.fixture
def test_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add(ZipData(
            zip_code="44105", state="OH", city="Cleveland",
            zillow_rent=1070, zillow_home_value=87000,
            rent_to_price_ratio=1.23, vacancy_rate=10.0,
            job_growth_pct=2.5, operating_cost_pct=22.9,
            rent_to_income_pct=36.7, population_growth_pct=None,
            small_mf_pct=12.0, insurance_annual=1200,
            median_income=35000, median_home_value=85000,
            owner_occupied=5000, renter_occupied=5800,
            total_housing_units=12000,
        ))
        session.add(ZipData(
            zip_code="46201", state="IN", city="Indianapolis",
            zillow_rent=1220, zillow_home_value=182000,
            rent_to_price_ratio=0.67, vacancy_rate=5.0,
            job_growth_pct=3.2, operating_cost_pct=30.0,
            rent_to_income_pct=25.0, population_growth_pct=1.2,
            small_mf_pct=8.5, insurance_annual=1300,
            median_income=48000, median_home_value=180000,
            owner_occupied=6000, renter_occupied=4000,
            total_housing_units=11000,
        ))
        session.add(ZipData(
            zip_code="10001", state="NY", city="New York",
            zillow_rent=3500, zillow_home_value=900000,
            rent_to_price_ratio=0.39, vacancy_rate=3.0,
            job_growth_pct=1.5, operating_cost_pct=45.0,
            rent_to_income_pct=50.0, population_growth_pct=0.3,
            insurance_annual=1600,
            median_income=80000,
        ))
        session.add(StateRegulation(state_code="NY", state_name="New York", is_excluded=True))
        session.add(HudFmr(
            zip_code="44105", fiscal_year=2025,
            br0=650, br1=750, br2=950, br3=1200, br4=1400,
            smallarea_status=True,
        ))
        session.commit()

    def override_get_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield engine
    app.dependency_overrides.clear()


@pytest.fixture
def client(test_db):
    return TestClient(app)


class TestScoresEndpoint:
    def test_returns_ranked_zips(self, client):
        resp = client.get("/api/scores?market_size=none")
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert len(data["results"]) > 0
        scores = [r["composite_score"] for r in data["results"] if r["composite_score"] is not None]
        assert scores == sorted(scores, reverse=True)

    def test_excluded_states_filtered(self, client):
        resp = client.get("/api/scores?market_size=none")
        data = resp.json()
        states = {r["state"] for r in data["results"]}
        assert "NY" not in states

    def test_custom_weights(self, client):
        resp = client.get("/api/scores?w_rent_to_price_ratio=50&w_job_growth_pct=50&w_vacancy_rate=0&w_operating_cost_pct=0&w_rent_to_income_pct=0&w_population_growth_pct=0&min_completeness=0&market_size=none")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["results"]) > 0

    def test_budget_filter(self, client):
        resp = client.get("/api/scores?budget_min=50000&budget_max=100000&market_size=none")
        data = resp.json()
        zips = [r["zip_code"] for r in data["results"]]
        assert "44105" in zips
        assert "46201" not in zips

    def test_result_shape(self, client):
        resp = client.get("/api/scores?market_size=none")
        data = resp.json()
        r = data["results"][0]
        assert "zip_code" in r
        assert "city" in r
        assert "state" in r
        assert "composite_score" in r
        assert "scores" in r
        assert "data_completeness" in r
        assert "price" in r


class TestZipDetailEndpoint:
    def test_returns_zip_detail(self, client):
        resp = client.get("/api/zip/44105")
        assert resp.status_code == 200
        data = resp.json()
        assert data["zip_code"] == "44105"
        assert data["city"] == "Cleveland"
        assert "composite_score" in data
        assert "scores" in data
        assert "context" in data

    def test_context_has_display_metrics(self, client):
        resp = client.get("/api/zip/44105")
        data = resp.json()
        ctx = data["context"]
        assert "median_income" in ctx
        assert "renter_pct" in ctx
        assert "hud_fmr" in ctx
        assert "rent_confidence_gap_pct" in ctx
        assert "section_8_ratio" in ctx
        assert "operating_cost_breakdown" in ctx

    def test_hud_fmr_included(self, client):
        resp = client.get("/api/zip/44105")
        data = resp.json()
        fmr = data["context"]["hud_fmr"]
        assert fmr["br2"] == 950
        assert fmr["br3"] == 1200

    def test_unknown_zip_returns_404(self, client):
        resp = client.get("/api/zip/99999")
        assert resp.status_code == 404
