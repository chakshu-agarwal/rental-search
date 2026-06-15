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
            rent_to_income_pct=36.7, small_mf_pct=12.0,
            insurance_annual=1200, median_income=35000,
            owner_occupied=5000, renter_occupied=5800,
            total_housing_units=12000,
        ))
        session.add(ZipData(
            zip_code="46201", state="IN", city="Indianapolis",
            zillow_rent=1220, zillow_home_value=182000,
            rent_to_price_ratio=0.67, vacancy_rate=5.0,
            job_growth_pct=3.2, operating_cost_pct=30.0,
            rent_to_income_pct=25.0, population_growth_pct=1.2,
            insurance_annual=1300, median_income=48000,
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


class TestHomePage:
    def test_homepage_returns_html(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]

    def test_homepage_contains_key_elements(self, client):
        resp = client.get("/")
        html = resp.text
        assert "Rental Screener" in html
        assert "Scoring" in html or "scoring" in html


class TestScreenerPage:
    def test_screener_returns_html(self, client):
        resp = client.get("/screener")
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]

    def test_screener_contains_results(self, client):
        # Test data has small ZIPs that don't pass market size filter
        # The screener page should still render (might have 0 results with default filter)
        resp = client.get("/screener")
        html = resp.text
        assert "Top ZIP Codes" in html

    def test_screener_has_scoring_controls(self, client):
        resp = client.get("/screener")
        html = resp.text
        assert "Rent-to-Price" in html
        assert "Job Growth" in html

    def test_screener_has_state_filter(self, client):
        resp = client.get("/screener")
        html = resp.text
        assert "include_state" in html or "states" in html


class TestHTMXPartials:
    def test_scores_returns_html_for_htmx(self, client):
        resp = client.get("/api/scores?market_size=none", headers={"HX-Request": "true"})
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]
        assert "44105" in resp.text

    def test_scores_returns_json_without_htmx(self, client):
        resp = client.get("/api/scores?market_size=none")
        assert resp.status_code == 200
        assert "application/json" in resp.headers["content-type"]

    def test_zip_detail_returns_html_for_htmx(self, client):
        resp = client.get("/api/zip/44105", headers={"HX-Request": "true"})
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]
        assert "Cleveland" in resp.text

    def test_zip_detail_returns_json_without_htmx(self, client):
        resp = client.get("/api/zip/44105")
        assert resp.status_code == 200
        assert "application/json" in resp.headers["content-type"]
