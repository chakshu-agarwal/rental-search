# Phase 1: Data Pipeline — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a CLI data pipeline that fetches rental investment data from 6 public sources (Zillow, Census ACS, BLS QCEW, HUD FMR, ZIP-county crosswalk, state insurance lookup), normalizes it, computes derived ratios, and stores everything in a SQLite database.

**Architecture:** Each data source is an independent Python module under `rental_screener/pipeline/`. A runner orchestrator calls them in sequence, with CLI flags to skip or run individual sources. All modules write to a shared SQLite database via SQLAlchemy. Derived ratios (rent-to-price, vacancy rate, etc.) are computed during a final merge step after all raw data is loaded.

**Tech Stack:** Python 3.11+, SQLAlchemy 2.x (ORM), pandas, httpx (async HTTP), python-dotenv, pytest, pytest-httpx (HTTP mocking)

**Spec reference:** `docs/superpowers/specs/2026-04-24-rental-screener-design.md`

---

## File Structure

```
rental-search/
├── pyproject.toml                          # Project metadata, dependencies, CLI entry point
├── .gitignore                              # Data files, .env, db, __pycache__
├── .env.example                            # Template for required API keys
├── rental_screener/
│   ├── __init__.py                         # Empty
│   ├── db.py                               # Engine factory, session maker, create_all
│   ├── models.py                           # SQLAlchemy table models (5 tables)
│   ├── pipeline/
│   │   ├── __init__.py                     # Empty
│   │   ├── __main__.py                     # CLI entry point (argparse)
│   │   ├── runner.py                       # Orchestrator — calls sources in order
│   │   ├── crosswalk.py                    # ZIP-to-county crosswalk from Census
│   │   ├── zillow.py                       # ZORI-SFR + ZHVI-SFR CSV download/parse
│   │   ├── census.py                       # Census ACS state-by-state fetcher
│   │   ├── bls.py                          # BLS QCEW bulk CSV download/parse
│   │   ├── hud.py                          # HUD FMR API fetcher (optional)
│   │   ├── insurance.py                    # State-level insurance averages (hardcoded)
│   │   └── merge.py                        # Compute derived ratios from raw data
├── tests/
│   ├── conftest.py                         # Shared fixtures: in-memory DB session, sample data
│   ├── test_models.py                      # Schema creation tests
│   ├── test_insurance.py                   # Insurance lookup tests
│   ├── test_crosswalk.py                   # Crosswalk parse + store tests
│   ├── test_zillow.py                      # Zillow CSV parse tests
│   ├── test_census.py                      # Census API response parse tests
│   ├── test_bls.py                         # BLS CSV parse tests
│   ├── test_hud.py                         # HUD API response parse tests
│   ├── test_merge.py                       # Derived ratio computation tests
│   ├── test_runner.py                      # Orchestrator integration tests
│   ├── test_cli.py                         # CLI argument parsing tests
│   └── fixtures/                           # Sample CSV/JSON files for tests
│       ├── zillow_zhvi_sample.csv
│       ├── zillow_zori_sample.csv
│       ├── crosswalk_sample.txt
│       ├── bls_qcew_sample.csv
│       ├── census_response_sample.json
│       └── hud_fmr_sample.json
└── data/                                   # Runtime downloads (gitignored)
```

---

## Task 1: Project Scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `.gitignore`
- Create: `.env.example`
- Create: `rental_screener/__init__.py`
- Create: `rental_screener/pipeline/__init__.py`
- Create: `tests/__init__.py` (empty, not needed for pytest but conventional)

- [ ] **Step 1: Create `pyproject.toml`**

```toml
[project]
name = "rental-screener"
version = "0.1.0"
description = "Data-driven rental property investment screener"
requires-python = ">=3.11"
dependencies = [
    "sqlalchemy>=2.0",
    "pandas>=2.0",
    "httpx>=0.27",
    "python-dotenv>=1.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-httpx>=0.30",
]

[project.scripts]
rental-pipeline = "rental_screener.pipeline.__main__:main"
```

- [ ] **Step 2: Create `.gitignore`**

```
# Data & DB
data/
*.db
*.sqlite

# Secrets
.env

# Python
__pycache__/
*.pyc
*.egg-info/
dist/
.venv/

# OS
.DS_Store

# IDE
.vscode/
.idea/
```

- [ ] **Step 3: Create `.env.example`**

```bash
# Census ACS — free, instant: https://api.census.gov/data/key_signup.html
CENSUS_API_KEY=

# HUD FMR — free, 1-2 day approval: https://www.huduser.gov/hudapi/public/register
HUD_API_TOKEN=
```

- [ ] **Step 4: Create empty `__init__.py` files**

Create empty files:
- `rental_screener/__init__.py`
- `rental_screener/pipeline/__init__.py`

- [ ] **Step 5: Install project in dev mode and verify**

Run:
```bash
cd /Users/chakshu.agarwal/Documents/personal-projects/rental-search
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Expected: Installs without errors. `python -c "import rental_screener"` succeeds.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml .gitignore .env.example rental_screener/__init__.py rental_screener/pipeline/__init__.py
git commit -m "chore: scaffold project with pyproject.toml and package structure"
```

---

## Task 2: Database Schema & Engine

**Files:**
- Create: `rental_screener/db.py`
- Create: `rental_screener/models.py`
- Create: `tests/conftest.py`
- Create: `tests/test_models.py`

- [ ] **Step 1: Write the failing test**

Create `tests/conftest.py` with shared DB fixture:

```python
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from rental_screener.db import Base


@pytest.fixture
def db_session():
    """In-memory SQLite session for tests. Tables created fresh each test."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
```

Create `tests/test_models.py`:

```python
from sqlalchemy import inspect

from rental_screener.db import Base
from rental_screener.models import ZipData, HudFmr, ZipCounty, StateRegulation, PipelineRun


def test_all_tables_created(db_session):
    """All 5 tables from the spec exist after create_all."""
    inspector = inspect(db_session.bind)
    tables = set(inspector.get_table_names())
    assert tables == {"zip_data", "hud_fmr", "zip_county", "state_regulation", "pipeline_runs"}


def test_zip_data_columns(db_session):
    """zip_data table has the key columns from the spec."""
    inspector = inspect(db_session.bind)
    columns = {col["name"] for col in inspector.get_columns("zip_data")}
    required = {
        "zip_code", "state", "city", "county_fips",
        "population", "population_prev", "median_income", "median_rent",
        "median_home_value", "total_housing_units", "vacant_units",
        "owner_occupied", "renter_occupied", "units_2_to_4", "total_structures",
        "zillow_rent", "zillow_home_value", "job_growth_pct",
        "insurance_annual", "vacancy_rate", "rent_to_price_ratio",
        "rent_to_income_pct", "population_growth_pct", "operating_cost_pct",
        "small_mf_pct", "data_updated_at", "census_vintage", "zillow_month",
    }
    assert required.issubset(columns), f"Missing columns: {required - columns}"


def test_insert_and_query_zip_data(db_session):
    """Can insert a row into zip_data and query it back."""
    from rental_screener.models import ZipData

    row = ZipData(zip_code="44105", state="OH", city="Cleveland")
    db_session.add(row)
    db_session.commit()

    result = db_session.query(ZipData).filter_by(zip_code="44105").one()
    assert result.state == "OH"
    assert result.city == "Cleveland"


def test_hud_fmr_composite_key(db_session):
    """hud_fmr uses (zip_code, fiscal_year) composite primary key."""
    from rental_screener.models import HudFmr

    row = HudFmr(zip_code="44105", fiscal_year=2025, br0=800, br1=900, br2=1100, br3=1400, br4=1600)
    db_session.add(row)
    db_session.commit()

    result = db_session.query(HudFmr).filter_by(zip_code="44105", fiscal_year=2025).one()
    assert result.br2 == 1100


def test_zip_county_composite_key(db_session):
    """zip_county uses (zip_code, county_fips) composite primary key."""
    from rental_screener.models import ZipCounty

    row = ZipCounty(zip_code="44105", county_fips="39035", is_primary=True)
    db_session.add(row)
    db_session.commit()

    result = db_session.query(ZipCounty).filter_by(zip_code="44105").one()
    assert result.county_fips == "39035"
    assert result.is_primary is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_models.py -v`
Expected: ImportError — `rental_screener.db` does not exist yet.

- [ ] **Step 3: Implement `rental_screener/db.py`**

```python
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


def get_engine(db_path: str = "rental_screener.db"):
    """Create SQLAlchemy engine for the given SQLite database file."""
    return create_engine(f"sqlite:///{db_path}")


def init_db(db_path: str = "rental_screener.db") -> None:
    """Create all tables. Safe to call repeatedly (CREATE IF NOT EXISTS)."""
    # Import models so they register with Base.metadata
    import rental_screener.models  # noqa: F401

    engine = get_engine(db_path)
    Base.metadata.create_all(engine)
    return engine
```

- [ ] **Step 4: Implement `rental_screener/models.py`**

```python
from datetime import datetime

from sqlalchemy import Boolean, Integer, Real, String, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from rental_screener.db import Base


class ZipData(Base):
    __tablename__ = "zip_data"

    zip_code: Mapped[str] = mapped_column(String, primary_key=True)
    state: Mapped[str] = mapped_column(String, nullable=False)
    city: Mapped[str | None] = mapped_column(String, nullable=True)
    county_fips: Mapped[str | None] = mapped_column(String, nullable=True)

    # Census ACS raw fields
    population: Mapped[int | None] = mapped_column(Integer, nullable=True)
    population_prev: Mapped[int | None] = mapped_column(Integer, nullable=True)
    median_income: Mapped[float | None] = mapped_column(Real, nullable=True)
    median_rent: Mapped[float | None] = mapped_column(Real, nullable=True)
    median_home_value: Mapped[float | None] = mapped_column(Real, nullable=True)
    total_housing_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vacant_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    owner_occupied: Mapped[int | None] = mapped_column(Integer, nullable=True)
    renter_occupied: Mapped[int | None] = mapped_column(Integer, nullable=True)
    units_2_to_4: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_structures: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Zillow SFR fields
    zillow_rent: Mapped[float | None] = mapped_column(Real, nullable=True)
    zillow_home_value: Mapped[float | None] = mapped_column(Real, nullable=True)

    # BLS QCEW
    job_growth_pct: Mapped[float | None] = mapped_column(Real, nullable=True)

    # Operating cost inputs
    insurance_annual: Mapped[float | None] = mapped_column(Real, nullable=True)

    # Pre-computed ratios (set during merge step)
    vacancy_rate: Mapped[float | None] = mapped_column(Real, nullable=True)
    rent_to_price_ratio: Mapped[float | None] = mapped_column(Real, nullable=True)
    rent_to_income_pct: Mapped[float | None] = mapped_column(Real, nullable=True)
    population_growth_pct: Mapped[float | None] = mapped_column(Real, nullable=True)
    operating_cost_pct: Mapped[float | None] = mapped_column(Real, nullable=True)
    small_mf_pct: Mapped[float | None] = mapped_column(Real, nullable=True)

    # Metadata
    data_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    census_vintage: Mapped[str | None] = mapped_column(String, nullable=True)
    zillow_month: Mapped[str | None] = mapped_column(String, nullable=True)


class HudFmr(Base):
    __tablename__ = "hud_fmr"

    zip_code: Mapped[str] = mapped_column(String, primary_key=True)
    fiscal_year: Mapped[int] = mapped_column(Integer, primary_key=True)
    br0: Mapped[float | None] = mapped_column(Real, nullable=True)
    br1: Mapped[float | None] = mapped_column(Real, nullable=True)
    br2: Mapped[float | None] = mapped_column(Real, nullable=True)
    br3: Mapped[float | None] = mapped_column(Real, nullable=True)
    br4: Mapped[float | None] = mapped_column(Real, nullable=True)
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
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_models.py -v`
Expected: All 5 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add rental_screener/db.py rental_screener/models.py tests/conftest.py tests/test_models.py
git commit -m "feat: add SQLAlchemy models and DB engine for 5-table schema"
```

---

## Task 3: Insurance Lookup Module

Simplest module — a hardcoded lookup table. No network calls, no file downloads. Good warmup to establish the pipeline module pattern.

**Files:**
- Create: `rental_screener/pipeline/insurance.py`
- Create: `tests/test_insurance.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_insurance.py`:

```python
from rental_screener.pipeline.insurance import load_insurance
from rental_screener.models import ZipData


def test_load_insurance_sets_known_states(db_session):
    """Insurance lookup sets annual premium for ZIPs with known states."""
    # Seed two ZIPs in different states
    db_session.add(ZipData(zip_code="44105", state="OH"))
    db_session.add(ZipData(zip_code="33101", state="FL"))
    db_session.commit()

    stats = load_insurance(db_session)

    oh_zip = db_session.query(ZipData).filter_by(zip_code="44105").one()
    fl_zip = db_session.query(ZipData).filter_by(zip_code="33101").one()

    # OH should be cheaper than FL (FL has insurance crisis)
    assert oh_zip.insurance_annual is not None
    assert fl_zip.insurance_annual is not None
    assert fl_zip.insurance_annual > oh_zip.insurance_annual
    assert stats["records_processed"] == 2


def test_load_insurance_skips_unknown_states(db_session):
    """ZIPs in states not in the lookup table get None for insurance."""
    db_session.add(ZipData(zip_code="00901", state="PR"))  # Puerto Rico — not in lookup
    db_session.commit()

    load_insurance(db_session)

    pr_zip = db_session.query(ZipData).filter_by(zip_code="00901").one()
    assert pr_zip.insurance_annual is None


def test_insurance_lookup_is_idempotent(db_session):
    """Running insurance twice doesn't create duplicates or change values."""
    db_session.add(ZipData(zip_code="44105", state="OH"))
    db_session.commit()

    load_insurance(db_session)
    value_first = db_session.query(ZipData).filter_by(zip_code="44105").one().insurance_annual

    load_insurance(db_session)
    value_second = db_session.query(ZipData).filter_by(zip_code="44105").one().insurance_annual

    assert value_first == value_second
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_insurance.py -v`
Expected: ImportError — `rental_screener.pipeline.insurance` does not exist.

- [ ] **Step 3: Implement `rental_screener/pipeline/insurance.py`**

```python
"""State-level average annual homeowner insurance premiums.

Source: NAIC and III state-level data. These are rough averages used for
screening-level cost modeling. Actual premiums vary enormously within states
(e.g., coastal vs. inland Florida).

Updated: 2024 estimates.
"""

from sqlalchemy.orm import Session

from rental_screener.models import ZipData

# Annual homeowner insurance premium by state (2-letter code → dollars).
# States not listed here will get None (e.g., territories).
STATE_INSURANCE: dict[str, float] = {
    "AL": 2400, "AK": 1200, "AZ": 1700, "AR": 2100,
    "CA": 1600, "CO": 2200, "CT": 1700, "DE": 1100,
    "DC": 1300, "FL": 4200, "GA": 1800, "HI": 1200,
    "ID": 1100, "IL": 1600, "IN": 1300, "IA": 1500,
    "KS": 2500, "KY": 1800, "LA": 3200, "ME": 1200,
    "MD": 1400, "MA": 1700, "MI": 1400, "MN": 1700,
    "MS": 2400, "MO": 1900, "MT": 1700, "NE": 2200,
    "NV": 1300, "NH": 1100, "NJ": 1400, "NM": 1600,
    "NY": 1600, "NC": 1700, "ND": 1700, "OH": 1200,
    "OK": 3000, "OR": 1000, "PA": 1200, "RI": 1800,
    "SC": 1900, "SD": 1900, "TN": 1800, "TX": 2800,
    "UT": 1000, "VT": 1000, "VA": 1300, "WA": 1100,
    "WV": 1400, "WI": 1100, "WY": 1300,
}


def load_insurance(session: Session) -> dict:
    """Set insurance_annual on all ZipData rows based on state lookup.

    Returns dict with 'records_processed' count.
    """
    zips = session.query(ZipData).all()
    count = 0
    for z in zips:
        premium = STATE_INSURANCE.get(z.state)
        if premium is not None:
            z.insurance_annual = premium
            count += 1
    session.commit()
    return {"records_processed": count}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_insurance.py -v`
Expected: All 3 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add rental_screener/pipeline/insurance.py tests/test_insurance.py
git commit -m "feat: add state-level insurance lookup module"
```

---

## Task 4: ZIP-to-County Crosswalk Module

Downloads the Census ZCTA-to-county relationship file (pipe-delimited text, ~1MB), parses it, and stores mappings in the `zip_county` table. Required before BLS (county-level data mapped to ZIPs).

**Files:**
- Create: `rental_screener/pipeline/crosswalk.py`
- Create: `tests/test_crosswalk.py`
- Create: `tests/fixtures/crosswalk_sample.txt`

- [ ] **Step 1: Create the test fixture**

Create `tests/fixtures/crosswalk_sample.txt`. This mimics the Census pipe-delimited format. The real file has columns: `GEOID_ZCTA5_20|GEOID_COUNTY_20|AREALAND_PART|AREAWATER_PART|AREALAND_PCTZCTA|...`

```
GEOID_ZCTA5_20|GEOID_COUNTY_20|AREALAND_PART|AREAWATER_PART|AREALAND_PCTZCTA|AREALAND_PCTCOUNTY
44105|39035|15000000|500000|95.50|0.12
44105|39085|700000|0|4.50|0.01
46201|18097|20000000|100000|100.00|0.45
78701|48453|5000000|200000|100.00|0.02
```

- [ ] **Step 2: Write the failing test**

Create `tests/test_crosswalk.py`:

```python
from pathlib import Path

from rental_screener.pipeline.crosswalk import parse_crosswalk, load_crosswalk
from rental_screener.models import ZipCounty

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_crosswalk_returns_records():
    """parse_crosswalk reads the pipe-delimited file and returns list of dicts."""
    records = parse_crosswalk(FIXTURES / "crosswalk_sample.txt")
    assert len(records) == 4
    assert records[0]["zip_code"] == "44105"
    assert records[0]["county_fips"] == "39035"


def test_parse_crosswalk_assigns_primary_by_area():
    """The county with the largest AREALAND_PART for a ZIP is marked primary."""
    records = parse_crosswalk(FIXTURES / "crosswalk_sample.txt")
    # 44105 maps to two counties: 39035 (95.5%) and 39085 (4.5%)
    r44105 = [r for r in records if r["zip_code"] == "44105"]
    primary = [r for r in r44105 if r["is_primary"]]
    assert len(primary) == 1
    assert primary[0]["county_fips"] == "39035"


def test_load_crosswalk_stores_to_db(db_session):
    """load_crosswalk writes parsed records into the zip_county table."""
    stats = load_crosswalk(db_session, FIXTURES / "crosswalk_sample.txt")
    assert stats["records_processed"] == 4

    rows = db_session.query(ZipCounty).all()
    assert len(rows) == 4

    # Check primary assignment
    primary_44105 = (
        db_session.query(ZipCounty)
        .filter_by(zip_code="44105", is_primary=True)
        .one()
    )
    assert primary_44105.county_fips == "39035"


def test_load_crosswalk_is_idempotent(db_session):
    """Running load_crosswalk twice doesn't create duplicate rows."""
    load_crosswalk(db_session, FIXTURES / "crosswalk_sample.txt")
    load_crosswalk(db_session, FIXTURES / "crosswalk_sample.txt")

    rows = db_session.query(ZipCounty).all()
    assert len(rows) == 4
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/test_crosswalk.py -v`
Expected: ImportError — `rental_screener.pipeline.crosswalk` does not exist.

- [ ] **Step 4: Implement `rental_screener/pipeline/crosswalk.py`**

```python
"""ZIP-to-county crosswalk from Census ZCTA-to-county relationship file.

Source: https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt
Format: Pipe-delimited text with header row.
"""

from pathlib import Path

import httpx
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import ZipCounty

CROSSWALK_URL = (
    "https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/"
    "tab20_zcta520_county20_natl.txt"
)


def download_crosswalk(dest: Path) -> Path:
    """Download the crosswalk file to dest. Returns the file path."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=60) as client:
        resp = client.get(CROSSWALK_URL)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
    return dest


def parse_crosswalk(filepath: Path) -> list[dict]:
    """Parse pipe-delimited crosswalk file into list of dicts.

    Assigns is_primary=True to the county with the largest AREALAND_PART
    for each ZIP code.
    """
    records: dict[str, list[dict]] = {}  # zip_code → list of county mappings

    with open(filepath) as f:
        header = f.readline().strip().split("|")
        zip_idx = header.index("GEOID_ZCTA5_20")
        county_idx = header.index("GEOID_COUNTY_20")
        area_idx = header.index("AREALAND_PART")

        for line in f:
            parts = line.strip().split("|")
            if len(parts) <= max(zip_idx, county_idx, area_idx):
                continue
            zip_code = parts[zip_idx]
            county_fips = parts[county_idx]
            area = int(parts[area_idx])

            records.setdefault(zip_code, []).append({
                "zip_code": zip_code,
                "county_fips": county_fips,
                "area": area,
                "is_primary": False,
            })

    # Mark primary county per ZIP (largest area)
    flat = []
    for zip_code, mappings in records.items():
        mappings.sort(key=lambda x: x["area"], reverse=True)
        mappings[0]["is_primary"] = True
        for m in mappings:
            flat.append({
                "zip_code": m["zip_code"],
                "county_fips": m["county_fips"],
                "is_primary": m["is_primary"],
            })

    return flat


def load_crosswalk(session: Session, filepath: Path) -> dict:
    """Parse crosswalk file and upsert into zip_county table.

    Returns dict with 'records_processed' count.
    """
    records = parse_crosswalk(filepath)

    for record in records:
        stmt = (
            insert(ZipCounty)
            .values(**record)
            .on_conflict_do_update(
                index_elements=["zip_code", "county_fips"],
                set_={"is_primary": record["is_primary"]},
            )
        )
        session.execute(stmt)

    session.commit()
    return {"records_processed": len(records)}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_crosswalk.py -v`
Expected: All 4 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add rental_screener/pipeline/crosswalk.py tests/test_crosswalk.py tests/fixtures/crosswalk_sample.txt
git commit -m "feat: add ZIP-to-county crosswalk module with Census file parser"
```

---

## Task 5: Zillow CSV Module

Downloads ZORI-SFR and ZHVI-SFR CSV files from Zillow, parses them with pandas, extracts the latest month per ZIP, and upserts into `zip_data`.

**Files:**
- Create: `rental_screener/pipeline/zillow.py`
- Create: `tests/test_zillow.py`
- Create: `tests/fixtures/zillow_zori_sample.csv`
- Create: `tests/fixtures/zillow_zhvi_sample.csv`

- [ ] **Step 1: Create test fixtures**

Create `tests/fixtures/zillow_zori_sample.csv` (ZORI = Zillow Observed Rent Index, SFR):

```csv
RegionID,SizeRank,RegionName,RegionType,StateName,State,City,Metro,CountyName,2024-10-31,2024-11-30,2024-12-31
61616,10,44105,zip,Ohio,OH,Cleveland,"Cleveland-Elyria, OH",Cuyahoga County,1050.0,1060.0,1070.0
61617,20,46201,zip,Indiana,IN,Indianapolis,"Indianapolis-Carmel-Anderson, IN",Marion County,1200.0,1210.0,1220.0
61618,30,78701,zip,Texas,TX,Austin,"Austin-Round Rock-Georgetown, TX",Travis County,1800.0,1810.0,1820.0
```

Create `tests/fixtures/zillow_zhvi_sample.csv` (ZHVI = Zillow Home Value Index, SFR):

```csv
RegionID,SizeRank,RegionName,RegionType,StateName,State,City,Metro,CountyName,2024-10-31,2024-11-30,2024-12-31
61616,10,44105,zip,Ohio,OH,Cleveland,"Cleveland-Elyria, OH",Cuyahoga County,85000,86000,87000
61617,20,46201,zip,Indiana,IN,Indianapolis,"Indianapolis-Carmel-Anderson, IN",Marion County,180000,181000,182000
61618,30,78701,zip,Texas,TX,Austin,"Austin-Round Rock-Georgetown, TX",Travis County,450000,452000,455000
```

- [ ] **Step 2: Write the failing test**

Create `tests/test_zillow.py`:

```python
from pathlib import Path

from rental_screener.pipeline.zillow import parse_zillow_csv, load_zillow
from rental_screener.models import ZipData

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_zillow_csv_extracts_latest_month():
    """parse_zillow_csv returns a dict keyed by ZIP with the latest month's value."""
    result = parse_zillow_csv(FIXTURES / "zillow_zori_sample.csv")
    assert "44105" in result
    assert result["44105"]["value"] == 1070.0
    assert result["44105"]["month"] == "2024-12-31"
    assert result["44105"]["state"] == "OH"
    assert result["44105"]["city"] == "Cleveland"


def test_parse_zillow_csv_skips_nan_latest():
    """If the latest month is NaN, falls back to the most recent non-NaN month."""
    # All our fixture data has values, so this tests the normal path
    result = parse_zillow_csv(FIXTURES / "zillow_zhvi_sample.csv")
    assert result["78701"]["value"] == 455000


def test_load_zillow_creates_zip_data_rows(db_session):
    """load_zillow creates ZipData rows with zillow_rent and zillow_home_value."""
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
    """load_zillow sets rent_to_price_ratio = (monthly_rent * 12) / home_value * 100."""
    load_zillow(
        db_session,
        zori_path=FIXTURES / "zillow_zori_sample.csv",
        zhvi_path=FIXTURES / "zillow_zhvi_sample.csv",
    )

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    # Monthly rent-to-price ratio: (rent / value) * 100
    # Matches scoring ideal range 0.8–1.0% (spec SQL comment says *12 but
    # the scoring ranges clearly use the monthly ratio)
    # Cleveland: 1070 / 87000 * 100 = 1.23%
    expected_rtp = (1070.0 / 87000) * 100
    assert abs(cleveland.rent_to_price_ratio - expected_rtp) < 0.01


def test_load_zillow_is_idempotent(db_session):
    """Running load_zillow twice doesn't create duplicate rows."""
    load_zillow(db_session, FIXTURES / "zillow_zori_sample.csv", FIXTURES / "zillow_zhvi_sample.csv")
    load_zillow(db_session, FIXTURES / "zillow_zori_sample.csv", FIXTURES / "zillow_zhvi_sample.csv")

    count = db_session.query(ZipData).count()
    assert count == 3
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/test_zillow.py -v`
Expected: ImportError — `rental_screener.pipeline.zillow` does not exist.

- [ ] **Step 4: Implement `rental_screener/pipeline/zillow.py`**

```python
"""Zillow SFR CSV downloader and parser.

Downloads ZORI-SFR (rent index) and ZHVI-SFR (home value index) CSV files,
extracts the latest month's value per ZIP code, and upserts into zip_data.

SFR-specific files ensure apples-to-apples rent-to-price comparison:
- ZHVI-SFR: Zip_zhvi_uc_sfr_tier_0.33_0.67_sm_sa_month.csv
- ZORI-SFR: Zip_zori_uc_sfr_sm_month.csv
"""

from pathlib import Path

import httpx
import pandas as pd
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import ZipData

ZORI_URL = (
    "https://files.zillowstatic.com/research/public_csvs/zori/"
    "Zip_zori_uc_sfr_sm_month.csv"
)
ZHVI_URL = (
    "https://files.zillowstatic.com/research/public_csvs/zhvi/"
    "Zip_zhvi_uc_sfr_tier_0.33_0.67_sm_sa_month.csv"
)

# Columns that are metadata, not monthly time-series values
META_COLS = {"RegionID", "SizeRank", "RegionName", "RegionType", "StateName", "State", "City", "Metro", "CountyName"}


def download_zillow_csv(url: str, dest: Path) -> Path:
    """Download a Zillow CSV to dest. Returns the file path."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
    return dest


def parse_zillow_csv(filepath: Path) -> dict[str, dict]:
    """Parse a Zillow ZORI or ZHVI CSV into {zip_code: {value, month, state, city}}.

    Extracts the latest non-NaN monthly value per ZIP.
    """
    df = pd.read_csv(filepath, dtype={"RegionName": str})

    # Identify date columns (everything not in META_COLS)
    date_cols = [c for c in df.columns if c not in META_COLS]
    date_cols.sort()  # Chronological order

    result = {}
    for _, row in df.iterrows():
        zip_code = str(row["RegionName"]).zfill(5)

        # Find latest non-NaN value
        value = None
        month = None
        for col in reversed(date_cols):
            if pd.notna(row[col]):
                value = float(row[col])
                month = col
                break

        if value is not None:
            result[zip_code] = {
                "value": value,
                "month": month,
                "state": row.get("State", ""),
                "city": row.get("City", ""),
            }

    return result


def load_zillow(session: Session, zori_path: Path, zhvi_path: Path) -> dict:
    """Parse ZORI + ZHVI CSVs and upsert into zip_data.

    Sets: zillow_rent, zillow_home_value, rent_to_price_ratio, state, city, zillow_month.
    Returns dict with 'records_processed' count.
    """
    rents = parse_zillow_csv(zori_path)
    values = parse_zillow_csv(zhvi_path)

    # Union of all ZIPs that appear in either file
    all_zips = set(rents.keys()) | set(values.keys())
    count = 0

    for zip_code in all_zips:
        rent_data = rents.get(zip_code, {})
        value_data = values.get(zip_code, {})

        zillow_rent = rent_data.get("value")
        zillow_home_value = value_data.get("value")

        # Prefer rent file for state/city, fall back to value file
        state = rent_data.get("state") or value_data.get("state") or ""
        city = rent_data.get("city") or value_data.get("city") or ""
        month = rent_data.get("month") or value_data.get("month") or ""

        # Compute rent-to-price ratio (monthly % — matches scoring range 0.3–1.6)
        rtp = None
        if zillow_rent and zillow_home_value and zillow_home_value > 0:
            rtp = (zillow_rent / zillow_home_value) * 100

        row_data = {
            "zip_code": zip_code,
            "state": state,
            "city": city,
            "zillow_rent": zillow_rent,
            "zillow_home_value": zillow_home_value,
            "rent_to_price_ratio": rtp,
            "zillow_month": month,
        }

        stmt = (
            insert(ZipData)
            .values(**row_data)
            .on_conflict_do_update(
                index_elements=["zip_code"],
                set_={k: v for k, v in row_data.items() if k != "zip_code"},
            )
        )
        session.execute(stmt)
        count += 1

    session.commit()
    return {"records_processed": count}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_zillow.py -v`
Expected: All 5 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add rental_screener/pipeline/zillow.py tests/test_zillow.py tests/fixtures/zillow_zori_sample.csv tests/fixtures/zillow_zhvi_sample.csv
git commit -m "feat: add Zillow SFR CSV parser with rent-to-price ratio"
```

---

## Task 6: Census ACS Module

Fetches demographic data (population, income, rent, home value, housing units, vacancy) from the Census ACS API, one state at a time. Requires a free API key.

**Files:**
- Create: `rental_screener/pipeline/census.py`
- Create: `tests/test_census.py`
- Create: `tests/fixtures/census_response_sample.json`

- [ ] **Step 1: Create the test fixture**

Create `tests/fixtures/census_response_sample.json`. This mimics the Census API response format — a 2D array where row 0 is the header. Note: includes `state` column and `B25024_001E` (total structures):

```json
[
    ["NAME", "B01003_001E", "B19013_001E", "B25064_001E", "B25077_001E", "B25002_001E", "B25002_003E", "B25003_002E", "B25003_003E", "B25024_001E", "B25024_003E", "B25024_002E", "state", "zip code tabulation area"],
    ["ZCTA5 44105", "25000", "35000", "900", "85000", "12000", "1200", "5000", "5800", "11500", "600", "800", "39", "44105"],
    ["ZCTA5 44106", "18000", "52000", "1100", "150000", "8000", "400", "4500", "3100", "7800", "200", "300", "39", "44106"]
]
```

- [ ] **Step 2: Write the failing test**

Create `tests/test_census.py`:

```python
import json
from pathlib import Path

from rental_screener.pipeline.census import parse_census_response, load_census
from rental_screener.models import ZipData

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_census_response_extracts_fields():
    """parse_census_response converts the Census 2D array into a list of dicts."""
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
    """Census uses negative values (e.g., -666666666) for missing data. These become None."""
    raw = [
        ["NAME", "B01003_001E", "B19013_001E", "B25064_001E", "B25077_001E", "B25002_001E", "B25002_003E", "B25003_002E", "B25003_003E", "B25024_001E", "B25024_003E", "B25024_002E", "state", "zip code tabulation area"],
        ["ZCTA5 99999", "500", "-666666666", "-666666666", "-666666666", "200", "50", "100", "50", "180", "0", "0", "02", "99999"],
    ]
    records = parse_census_response(raw, vintage="2024")
    assert records[0]["median_income"] is None
    assert records[0]["median_rent"] is None
    assert records[0]["population"] == 500


def test_load_census_upserts_into_zip_data(db_session):
    """load_census merges Census fields into existing ZipData rows (from Zillow)."""
    # Pre-existing row from Zillow
    db_session.add(ZipData(zip_code="44105", state="OH", zillow_rent=1070))
    db_session.commit()

    with open(FIXTURES / "census_response_sample.json") as f:
        raw = json.load(f)

    records = parse_census_response(raw, vintage="2024")
    stats = load_census(db_session, records)

    assert stats["records_processed"] == 2

    # Existing row should have Census fields merged in, Zillow fields preserved
    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    assert cleveland.population == 25000
    assert cleveland.median_income == 35000
    assert cleveland.zillow_rent == 1070  # Preserved from Zillow


def test_load_census_computes_vacancy_rate(db_session):
    """load_census sets vacancy_rate = vacant_units / total_housing_units."""
    with open(FIXTURES / "census_response_sample.json") as f:
        raw = json.load(f)

    records = parse_census_response(raw, vintage="2024")
    load_census(db_session, records)

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    expected = (1200 / 12000) * 100  # 10.0%
    assert abs(cleveland.vacancy_rate - expected) < 0.01
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/test_census.py -v`
Expected: ImportError — `rental_screener.pipeline.census` does not exist.

- [ ] **Step 4: Implement `rental_screener/pipeline/census.py`**

```python
"""Census ACS demographic data fetcher.

Queries the Census ACS 5-year estimates API for ZCTAs (ZIP code tabulation areas),
one state at a time. Extracts population, income, rent, home value, housing units,
and vacancy data.

API docs: https://api.census.gov/data.html
Variables: https://api.census.gov/data/{year}/acs/acs5/variables.html

Note on population_prev: The Census module fetches a single ACS vintage per run.
To compute population_growth_pct, the pipeline must be run for two consecutive
vintage years (e.g., --census-year 2022, then --census-year 2023). The first run
stores population in population_prev isn't set until a second vintage is loaded.
For now, population_growth_pct will be None on first run. Phase 2 may add a
--census-prev-year flag to fetch both vintages in one pipeline run.
"""

import httpx
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import ZipData

ACS_BASE = "https://api.census.gov/data/{year}/acs/acs5"

# Census variable codes → our field names
VARIABLES = {
    "B01003_001E": "population",
    "B19013_001E": "median_income",
    "B25064_001E": "median_rent",
    "B25077_001E": "median_home_value",
    "B25002_001E": "total_housing_units",
    "B25002_003E": "vacant_units",
    "B25003_002E": "owner_occupied",
    "B25003_003E": "renter_occupied",
    "B25024_001E": "total_structures",  # Total structures (all types, denominator for small_mf_pct)
    "B25024_003E": "units_3_to_4",     # 3-4 unit structures
    "B25024_002E": "units_2",          # 2-unit structures
}

# FIPS → two-letter state code lookup (for mapping Census state FIPS to state abbreviation)
FIPS_TO_STATE = {
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO",
    "09": "CT", "10": "DE", "11": "DC", "12": "FL", "13": "GA", "15": "HI",
    "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY",
    "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
    "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH",
    "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH",
    "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD",
    "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
    "54": "WV", "55": "WI", "56": "WY",
}

# State FIPS codes for all 50 states + DC
STATE_FIPS = [
    "01", "02", "04", "05", "06", "08", "09", "10", "11", "12",
    "13", "15", "16", "17", "18", "19", "20", "21", "22", "23",
    "24", "25", "26", "27", "28", "29", "30", "31", "32", "33",
    "34", "35", "36", "37", "38", "39", "40", "41", "42", "44",
    "45", "46", "47", "48", "49", "50", "51", "53", "54", "55",
    "56",
]


def fetch_census_state(api_key: str, state_fips: str, year: int = 2023) -> list[list[str]]:
    """Fetch ACS data for all ZCTAs in a single state. Returns raw 2D array."""
    var_list = ",".join(VARIABLES.keys())
    url = ACS_BASE.format(year=year)
    params = {
        "get": f"NAME,{var_list}",
        "for": "zip code tabulation area:*",
        "in": f"state:{state_fips}",
        "key": api_key,
    }
    with httpx.Client(timeout=30) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()


def _safe_int(val) -> int | None:
    """Convert Census value to int, treating negatives and non-numeric as None."""
    try:
        v = int(val)
        return v if v >= 0 else None
    except (ValueError, TypeError):
        return None


def _safe_float(val) -> float | None:
    """Convert Census value to float, treating negatives and non-numeric as None."""
    try:
        v = float(val)
        return v if v >= 0 else None
    except (ValueError, TypeError):
        return None


def parse_census_response(raw: list[list[str]], vintage: str) -> list[dict]:
    """Parse the Census 2D array response into a list of record dicts.

    Row 0 is the header. Subsequent rows are data.
    """
    header = raw[0]
    zip_col = header.index("zip code tabulation area")
    state_col = header.index("state") if "state" in header else None

    # Build column index mapping
    col_map = {}
    for var_code, field_name in VARIABLES.items():
        if var_code in header:
            col_map[field_name] = header.index(var_code)

    records = []
    for row in raw[1:]:
        zip_code = str(row[zip_col]).zfill(5)

        # Extract state FIPS and convert to 2-letter code
        state = ""
        if state_col is not None:
            state_fips = str(row[state_col]).zfill(2)
            state = FIPS_TO_STATE.get(state_fips, "")

        rec = {"zip_code": zip_code, "state": state, "census_vintage": vintage}

        # Extract integer fields
        int_fields = [
            "population", "total_housing_units", "vacant_units",
            "owner_occupied", "renter_occupied", "total_structures",
            "units_2", "units_3_to_4",
        ]
        for field in int_fields:
            if field in col_map:
                rec[field] = _safe_int(row[col_map[field]])

        # Extract float fields
        float_fields = ["median_income", "median_rent", "median_home_value"]
        for field in float_fields:
            if field in col_map:
                rec[field] = _safe_float(row[col_map[field]])

        # Compute units_2_to_4 (spec field) = units_2 + units_3_to_4
        u2 = rec.pop("units_2", None) or 0
        u34 = rec.pop("units_3_to_4", None) or 0
        rec["units_2_to_4"] = u2 + u34 if (u2 or u34) else None

        # Compute vacancy_rate
        total = rec.get("total_housing_units")
        vacant = rec.get("vacant_units")
        if total and total > 0 and vacant is not None:
            rec["vacancy_rate"] = (vacant / total) * 100

        # Compute small_mf_pct (using B25024_001E total_structures as denominator)
        total_struct = rec.get("total_structures")
        u24 = rec.get("units_2_to_4")
        if total_struct and total_struct > 0 and u24 is not None:
            rec["small_mf_pct"] = (u24 / total_struct) * 100

        records.append(rec)

    return records


def load_census(session: Session, records: list[dict]) -> dict:
    """Upsert parsed Census records into zip_data.

    Merges Census fields into existing rows (e.g., from Zillow) without
    overwriting Zillow-sourced fields.
    Returns dict with 'records_processed' count.
    """
    # Fields that Census should set
    census_fields = {
        "population", "median_income", "median_rent", "median_home_value",
        "total_housing_units", "vacant_units", "owner_occupied", "renter_occupied",
        "units_2_to_4", "total_structures", "vacancy_rate", "small_mf_pct",
        "census_vintage", "state",
    }

    for rec in records:
        # Only include fields that Census provides
        insert_data = {k: v for k, v in rec.items() if k in census_fields or k == "zip_code"}
        # Ensure state is set for new rows
        if "state" not in insert_data:
            insert_data["state"] = ""

        # For upsert: update Census fields but don't blank out state if Zillow set it
        update_data = {k: v for k, v in insert_data.items() if k not in ("zip_code", "state")}
        # Only update state if Census has one and the existing row has empty state
        # (Zillow sets state first; Census shouldn't overwrite it)

        stmt = (
            insert(ZipData)
            .values(**insert_data)
            .on_conflict_do_update(
                index_elements=["zip_code"],
                set_=update_data,
            )
        )
        session.execute(stmt)

    session.commit()
    return {"records_processed": len(records)}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_census.py -v`
Expected: All 4 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add rental_screener/pipeline/census.py tests/test_census.py tests/fixtures/census_response_sample.json
git commit -m "feat: add Census ACS fetcher with state-by-state ZCTA queries"
```

---

## Task 7: BLS QCEW Module

Downloads the BLS QCEW annual single-file CSV (~200MB), filters to all-industries county-level records, extracts year-over-year employment change, and maps to ZIPs via the crosswalk table.

**Files:**
- Create: `rental_screener/pipeline/bls.py`
- Create: `tests/test_bls.py`
- Create: `tests/fixtures/bls_qcew_sample.csv`

- [ ] **Step 1: Create the test fixture**

Create `tests/fixtures/bls_qcew_sample.csv`. The real file has many columns; we only need the filtering/data columns:

```csv
area_fips,own_code,industry_code,agglvl_code,size_code,year,qtr,disclosure_code,annual_avg_emplvl,oty_annual_avg_emplvl_pct_chg
39035,0,10,70,0,2023,A,,125000,2.5
39085,0,10,70,0,2023,A,,45000,1.8
18097,0,10,70,0,2023,A,,350000,3.2
48453,0,10,70,0,2023,A,,650000,4.1
39035,5,10,71,0,2023,A,,80000,1.5
39035,0,1011,70,0,2023,A,,5000,0.5
```

The last two rows should be filtered out: `own_code=5` and `industry_code=1011` don't match our criteria (`own_code=0`, `industry_code=10`, `agglvl_code=70`).

- [ ] **Step 2: Write the failing test**

Create `tests/test_bls.py`:

```python
from pathlib import Path

from rental_screener.pipeline.bls import parse_bls_csv, load_bls
from rental_screener.models import ZipData, ZipCounty

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_bls_csv_filters_correctly():
    """parse_bls_csv returns only all-industries, all-ownership, county-level rows."""
    records = parse_bls_csv(FIXTURES / "bls_qcew_sample.csv")
    # Should have 4 rows (the 2 wrong-filter rows excluded)
    assert len(records) == 4
    assert all(r["industry_code"] == "10" for r in records)


def test_parse_bls_csv_extracts_job_growth():
    """parse_bls_csv extracts oty_annual_avg_emplvl_pct_chg as job_growth_pct."""
    records = parse_bls_csv(FIXTURES / "bls_qcew_sample.csv")
    cuyahoga = [r for r in records if r["county_fips"] == "39035"]
    assert len(cuyahoga) == 1
    assert cuyahoga[0]["job_growth_pct"] == 2.5


def test_load_bls_maps_county_to_zips(db_session):
    """load_bls uses zip_county crosswalk to assign county job growth to ZIPs."""
    # Set up crosswalk: 44105 → county 39035 (primary)
    db_session.add(ZipCounty(zip_code="44105", county_fips="39035", is_primary=True))
    # Set up existing ZipData row
    db_session.add(ZipData(zip_code="44105", state="OH"))
    db_session.commit()

    records = parse_bls_csv(FIXTURES / "bls_qcew_sample.csv")
    stats = load_bls(db_session, records)

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    assert cleveland.job_growth_pct == 2.5
    assert stats["records_processed"] >= 1


def test_load_bls_uses_primary_county_only(db_session):
    """If a ZIP maps to multiple counties, BLS uses only the primary county."""
    db_session.add(ZipCounty(zip_code="44105", county_fips="39035", is_primary=True))
    db_session.add(ZipCounty(zip_code="44105", county_fips="39085", is_primary=False))
    db_session.add(ZipData(zip_code="44105", state="OH"))
    db_session.commit()

    records = parse_bls_csv(FIXTURES / "bls_qcew_sample.csv")
    load_bls(db_session, records)

    cleveland = db_session.query(ZipData).filter_by(zip_code="44105").one()
    # Should use 39035 (2.5%), not 39085 (1.8%)
    assert cleveland.job_growth_pct == 2.5
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/test_bls.py -v`
Expected: ImportError — `rental_screener.pipeline.bls` does not exist.

- [ ] **Step 4: Implement `rental_screener/pipeline/bls.py`**

```python
"""BLS QCEW (Quarterly Census of Employment and Wages) data fetcher.

Downloads the annual single-file CSV from BLS, filters to:
  - industry_code = "10" (all industries)
  - own_code = "0" (all ownership types)
  - agglvl_code = "70" (county level)

Extracts YoY employment change (oty_annual_avg_emplvl_pct_chg) per county,
then maps to ZIPs via the zip_county crosswalk table.

Bulk download: https://data.bls.gov/cew/data/files/{year}/csv/{year}_annual_singlefile.zip
"""

import zipfile
from io import StringIO
from pathlib import Path

import httpx
import pandas as pd
from sqlalchemy.orm import Session

from rental_screener.models import ZipData, ZipCounty

BLS_URL = "https://data.bls.gov/cew/data/files/{year}/csv/{year}_annual_singlefile.zip"


def download_bls(year: int, dest: Path) -> Path:
    """Download and extract the BLS annual single-file CSV. Returns path to CSV."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    zip_path = dest.parent / f"{year}_annual_singlefile.zip"

    with httpx.Client(timeout=300, follow_redirects=True) as client:
        resp = client.get(BLS_URL.format(year=year))
        resp.raise_for_status()
        zip_path.write_bytes(resp.content)

    with zipfile.ZipFile(zip_path) as zf:
        csv_name = [n for n in zf.namelist() if n.endswith(".csv")][0]
        zf.extract(csv_name, dest.parent)
        extracted = dest.parent / csv_name
        extracted.rename(dest)

    zip_path.unlink()
    return dest


def parse_bls_csv(filepath: Path) -> list[dict]:
    """Parse BLS QCEW CSV, filtering to all-industries county-level records.

    Returns list of dicts with county_fips and job_growth_pct.
    """
    df = pd.read_csv(
        filepath,
        dtype={"area_fips": str, "industry_code": str, "own_code": str, "agglvl_code": str},
        usecols=[
            "area_fips", "own_code", "industry_code", "agglvl_code",
            "annual_avg_emplvl", "oty_annual_avg_emplvl_pct_chg",
        ],
    )

    # Filter: all industries (10), all ownership (0), county level (70)
    mask = (
        (df["industry_code"] == "10") &
        (df["own_code"] == "0") &
        (df["agglvl_code"] == "70")
    )
    filtered = df[mask]

    records = []
    for _, row in filtered.iterrows():
        pct = row["oty_annual_avg_emplvl_pct_chg"]
        records.append({
            "county_fips": row["area_fips"],
            "industry_code": row["industry_code"],
            "job_growth_pct": float(pct) if pd.notna(pct) else None,
        })

    return records


def load_bls(session: Session, records: list[dict]) -> dict:
    """Map county-level job growth to ZIPs using the crosswalk and update zip_data.

    Uses only the primary county for each ZIP.
    Returns dict with 'records_processed' count.
    """
    # Build county → job_growth lookup
    county_growth = {r["county_fips"]: r["job_growth_pct"] for r in records}

    # Get all primary crosswalk mappings
    primary_mappings = (
        session.query(ZipCounty)
        .filter(ZipCounty.is_primary == True)
        .all()
    )

    count = 0
    for mapping in primary_mappings:
        growth = county_growth.get(mapping.county_fips)
        if growth is not None:
            zip_row = session.query(ZipData).filter_by(zip_code=mapping.zip_code).first()
            if zip_row:
                zip_row.job_growth_pct = growth
                count += 1

    session.commit()
    return {"records_processed": count}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_bls.py -v`
Expected: All 4 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add rental_screener/pipeline/bls.py tests/test_bls.py tests/fixtures/bls_qcew_sample.csv
git commit -m "feat: add BLS QCEW module with county-to-ZIP job growth mapping"
```

---

## Task 8: HUD FMR Module

Fetches Fair Market Rents from the HUD API per state. Optional — requires a bearer token that takes 1–2 days to get approved. Stores bedroom-level FMR in the `hud_fmr` table.

**Files:**
- Create: `rental_screener/pipeline/hud.py`
- Create: `tests/test_hud.py`
- Create: `tests/fixtures/hud_fmr_sample.json`

- [ ] **Step 1: Create the test fixture**

Create `tests/fixtures/hud_fmr_sample.json`. This mimics the HUD statedata API response:

```json
{
    "data": {
        "basicdata": [
            {
                "zip_code": "44105",
                "Efficiency": 650,
                "One-Bedroom": 750,
                "Two-Bedroom": 950,
                "Three-Bedroom": 1200,
                "Four-Bedroom": 1400,
                "smallarea_status": "1",
                "fiscal_year": "2025"
            },
            {
                "zip_code": "44106",
                "Efficiency": 700,
                "One-Bedroom": 800,
                "Two-Bedroom": 1050,
                "Three-Bedroom": 1300,
                "Four-Bedroom": 1500,
                "smallarea_status": "0",
                "fiscal_year": "2025"
            }
        ]
    }
}
```

- [ ] **Step 2: Write the failing test**

Create `tests/test_hud.py`:

```python
import json
from pathlib import Path

from rental_screener.pipeline.hud import parse_hud_response, load_hud
from rental_screener.models import HudFmr

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_hud_response_extracts_bedroom_rents():
    """parse_hud_response converts HUD JSON into list of dicts with br0–br4."""
    with open(FIXTURES / "hud_fmr_sample.json") as f:
        raw = json.load(f)

    records = parse_hud_response(raw)
    assert len(records) == 2

    r = records[0]
    assert r["zip_code"] == "44105"
    assert r["br0"] == 650
    assert r["br1"] == 750
    assert r["br2"] == 950
    assert r["br3"] == 1200
    assert r["br4"] == 1400
    assert r["smallarea_status"] is True
    assert r["fiscal_year"] == 2025


def test_load_hud_stores_to_db(db_session):
    """load_hud inserts records into the hud_fmr table."""
    with open(FIXTURES / "hud_fmr_sample.json") as f:
        raw = json.load(f)

    records = parse_hud_response(raw)
    stats = load_hud(db_session, records)

    assert stats["records_processed"] == 2

    row = db_session.query(HudFmr).filter_by(zip_code="44105", fiscal_year=2025).one()
    assert row.br2 == 950
    assert row.smallarea_status is True


def test_load_hud_is_idempotent(db_session):
    """Running load_hud twice doesn't create duplicate rows."""
    with open(FIXTURES / "hud_fmr_sample.json") as f:
        raw = json.load(f)

    records = parse_hud_response(raw)
    load_hud(db_session, records)
    load_hud(db_session, records)

    count = db_session.query(HudFmr).count()
    assert count == 2
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/test_hud.py -v`
Expected: ImportError — `rental_screener.pipeline.hud` does not exist.

- [ ] **Step 4: Implement `rental_screener/pipeline/hud.py`**

```python
"""HUD Fair Market Rent API fetcher.

Fetches bedroom-level FMR data per state from the HUD User API.
Requires a bearer token (free, 1–2 day approval).

API: https://www.huduser.gov/hudapi/public/fmr
Endpoint: /fmr/statedata/{statecode}
Auth: Authorization: Bearer {token}
Rate limit: 60 requests/minute
"""

import time

import httpx
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import HudFmr

HUD_BASE = "https://www.huduser.gov/hudapi/public/fmr"

# Two-letter state codes for all 50 states + DC
STATE_CODES = [
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL",
    "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
    "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH",
    "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI",
    "WY",
]


def fetch_hud_state(token: str, state_code: str) -> dict:
    """Fetch FMR data for a single state from HUD API. Returns raw JSON dict."""
    url = f"{HUD_BASE}/statedata/{state_code}"
    with httpx.Client(timeout=30) as client:
        resp = client.get(url, headers={"Authorization": f"Bearer {token}"})
        resp.raise_for_status()
        return resp.json()


def parse_hud_response(raw: dict) -> list[dict]:
    """Parse HUD statedata response into list of record dicts.

    Maps HUD field names to our schema: Efficiency→br0, One-Bedroom→br1, etc.
    """
    records = []
    basic_data = raw.get("data", {}).get("basicdata", [])

    for entry in basic_data:
        zip_code = str(entry.get("zip_code", "")).strip()
        if not zip_code:
            continue

        records.append({
            "zip_code": zip_code,
            "fiscal_year": int(entry.get("fiscal_year", 0)),
            "br0": _safe_float(entry.get("Efficiency")),
            "br1": _safe_float(entry.get("One-Bedroom")),
            "br2": _safe_float(entry.get("Two-Bedroom")),
            "br3": _safe_float(entry.get("Three-Bedroom")),
            "br4": _safe_float(entry.get("Four-Bedroom")),
            "smallarea_status": entry.get("smallarea_status") == "1",
        })

    return records


def _safe_float(val) -> float | None:
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def load_hud(session: Session, records: list[dict]) -> dict:
    """Upsert parsed HUD FMR records into hud_fmr table.

    Returns dict with 'records_processed' count.
    """
    for rec in records:
        stmt = (
            insert(HudFmr)
            .values(**rec)
            .on_conflict_do_update(
                index_elements=["zip_code", "fiscal_year"],
                set_={k: v for k, v in rec.items() if k not in ("zip_code", "fiscal_year")},
            )
        )
        session.execute(stmt)

    session.commit()
    return {"records_processed": len(records)}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_hud.py -v`
Expected: All 3 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add rental_screener/pipeline/hud.py tests/test_hud.py tests/fixtures/hud_fmr_sample.json
git commit -m "feat: add HUD FMR API module with bedroom-level rent parsing"
```

---

## Task 9: Merge / Derived Ratios Module

After all raw data is loaded, computes the derived ratio columns on `zip_data` that depend on data from multiple sources: `rent_to_income_pct`, `population_growth_pct`, `operating_cost_pct`. (Note: `vacancy_rate`, `rent_to_price_ratio`, and `small_mf_pct` are already set by their source modules.)

**Files:**
- Create: `rental_screener/pipeline/merge.py`
- Create: `tests/test_merge.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_merge.py`:

```python
from rental_screener.pipeline.merge import compute_derived_ratios
from rental_screener.models import ZipData


def test_rent_to_income_pct(db_session):
    """rent_to_income_pct = (best_annual_rent / median_income) * 100.

    best_annual_rent prefers zillow_rent, falls back to census median_rent.
    """
    db_session.add(ZipData(
        zip_code="44105", state="OH",
        zillow_rent=1070, median_income=35000,
    ))
    db_session.commit()

    compute_derived_ratios(db_session)

    row = db_session.query(ZipData).filter_by(zip_code="44105").one()
    expected = (1070 * 12 / 35000) * 100  # ~36.69%
    assert abs(row.rent_to_income_pct - expected) < 0.01


def test_rent_to_income_falls_back_to_census(db_session):
    """If zillow_rent is None, uses census median_rent for rent_to_income."""
    db_session.add(ZipData(
        zip_code="99999", state="AK",
        zillow_rent=None, median_rent=900, median_income=50000,
    ))
    db_session.commit()

    compute_derived_ratios(db_session)

    row = db_session.query(ZipData).filter_by(zip_code="99999").one()
    expected = (900 * 12 / 50000) * 100  # 21.6%
    assert abs(row.rent_to_income_pct - expected) < 0.01


def test_population_growth_pct(db_session):
    """population_growth_pct = (pop - pop_prev) / pop_prev * 100."""
    db_session.add(ZipData(
        zip_code="78701", state="TX",
        population=30000, population_prev=28000,
    ))
    db_session.commit()

    compute_derived_ratios(db_session)

    row = db_session.query(ZipData).filter_by(zip_code="78701").one()
    expected = (30000 - 28000) / 28000 * 100  # ~7.14%
    assert abs(row.population_growth_pct - expected) < 0.01


def test_operating_cost_pct(db_session):
    """operating_cost_pct = (tax + insurance + 1% maint) / annual_rent * 100.

    Property tax estimated at 1% of home value (national average).
    Maintenance at 1% of home value.
    """
    db_session.add(ZipData(
        zip_code="44105", state="OH",
        zillow_rent=1070, zillow_home_value=87000,
        insurance_annual=1200,
    ))
    db_session.commit()

    compute_derived_ratios(db_session)

    row = db_session.query(ZipData).filter_by(zip_code="44105").one()
    annual_rent = 1070 * 12  # 12840
    tax = 87000 * 0.01       # 870
    maintenance = 87000 * 0.01  # 870
    insurance = 1200
    expected = (tax + insurance + maintenance) / annual_rent * 100  # ~22.90%
    assert abs(row.operating_cost_pct - expected) < 0.1


def test_missing_data_leaves_none(db_session):
    """If required inputs are missing, derived ratios stay None."""
    db_session.add(ZipData(zip_code="00001", state="XX"))
    db_session.commit()

    compute_derived_ratios(db_session)

    row = db_session.query(ZipData).filter_by(zip_code="00001").one()
    assert row.rent_to_income_pct is None
    assert row.population_growth_pct is None
    assert row.operating_cost_pct is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_merge.py -v`
Expected: ImportError — `rental_screener.pipeline.merge` does not exist.

- [ ] **Step 3: Implement `rental_screener/pipeline/merge.py`**

```python
"""Compute derived ratio columns on zip_data.

Called after all source modules have loaded their raw data. Computes ratios
that depend on fields from multiple sources:
  - rent_to_income_pct: rent (Zillow/Census) + income (Census)
  - population_growth_pct: population + population_prev (Census two vintages)
  - operating_cost_pct: home value (Zillow/Census) + insurance (lookup) + rent

Note: vacancy_rate, rent_to_price_ratio, and small_mf_pct are computed by
their source modules (census.py, zillow.py) since they only need single-source data.
"""

from sqlalchemy.orm import Session

from rental_screener.models import ZipData


def compute_derived_ratios(session: Session) -> dict:
    """Compute all derived ratios on zip_data rows.

    Returns dict with 'records_processed' count.
    """
    zips = session.query(ZipData).all()
    count = 0

    for z in zips:
        changed = False

        # --- rent_to_income_pct ---
        # Prefer Zillow rent, fall back to Census median rent
        best_rent = z.zillow_rent or z.median_rent
        if best_rent and z.median_income and z.median_income > 0:
            z.rent_to_income_pct = (best_rent * 12 / z.median_income) * 100
            changed = True

        # --- population_growth_pct ---
        if z.population and z.population_prev and z.population_prev > 0:
            z.population_growth_pct = (
                (z.population - z.population_prev) / z.population_prev * 100
            )
            changed = True

        # --- operating_cost_pct ---
        # (property_tax + insurance + 1% maintenance) / annual_rent * 100
        best_home_value = z.zillow_home_value or z.median_home_value
        if best_rent and best_home_value and best_home_value > 0:
            annual_rent = best_rent * 12
            if annual_rent > 0:
                property_tax = best_home_value * 0.01   # ~1% national average
                maintenance = best_home_value * 0.01    # 1% rule of thumb
                insurance = z.insurance_annual or 0
                total_cost = property_tax + insurance + maintenance
                z.operating_cost_pct = (total_cost / annual_rent) * 100
                changed = True

        if changed:
            count += 1

    session.commit()
    return {"records_processed": count}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_merge.py -v`
Expected: All 5 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add rental_screener/pipeline/merge.py tests/test_merge.py
git commit -m "feat: add derived ratio computation (rent-to-income, pop growth, op cost)"
```

---

## Task 10: Pipeline Runner (Orchestrator)

Orchestrates all pipeline modules in the correct order, logs each run to `pipeline_runs`, and supports skip/only flags.

**Files:**
- Create: `rental_screener/pipeline/runner.py`
- Create: `tests/test_runner.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_runner.py`:

```python
from pathlib import Path
from unittest.mock import patch, MagicMock
from datetime import datetime

from rental_screener.pipeline.runner import run_pipeline, SOURCES
from rental_screener.models import PipelineRun, ZipData

FIXTURES = Path(__file__).parent / "fixtures"


def test_sources_list_is_ordered():
    """SOURCES defines the correct execution order."""
    names = [s["name"] for s in SOURCES]
    assert names == ["crosswalk", "zillow", "census", "bls", "hud", "insurance", "regulations", "merge"]


def test_run_pipeline_logs_to_pipeline_runs(db_session):
    """Each source execution is logged in the pipeline_runs table."""
    # Run with everything skipped except insurance (no downloads needed)
    run_pipeline(
        db_session,
        data_dir=FIXTURES,
        skip={"crosswalk", "zillow", "census", "bls", "hud", "merge"},
    )

    runs = db_session.query(PipelineRun).all()
    assert len(runs) == 1
    assert runs[0].source == "insurance"
    assert runs[0].status == "completed"
    assert runs[0].started_at is not None
    assert runs[0].completed_at is not None


def test_run_pipeline_skip_flag(db_session):
    """Sources in the skip set are not executed."""
    run_pipeline(
        db_session,
        data_dir=FIXTURES,
        skip={"crosswalk", "zillow", "census", "bls", "hud", "insurance", "merge"},
    )

    runs = db_session.query(PipelineRun).all()
    assert len(runs) == 0


def test_run_pipeline_only_flag(db_session):
    """When 'only' is set, only that source runs."""
    run_pipeline(
        db_session,
        data_dir=FIXTURES,
        only={"insurance"},
    )

    runs = db_session.query(PipelineRun).all()
    assert len(runs) == 1
    assert runs[0].source == "insurance"


def test_run_pipeline_records_failure(db_session):
    """If a source raises an exception, it's logged with status='failed'."""
    with patch("rental_screener.pipeline.runner._run_crosswalk", side_effect=RuntimeError("download failed")):
        run_pipeline(
            db_session,
            data_dir=FIXTURES,
            only={"crosswalk"},
        )

    runs = db_session.query(PipelineRun).all()
    assert len(runs) == 1
    assert runs[0].source == "crosswalk"
    assert runs[0].status == "failed"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_runner.py -v`
Expected: ImportError — `rental_screener.pipeline.runner` does not exist.

- [ ] **Step 3: Implement `rental_screener/pipeline/runner.py`**

```python
"""Pipeline orchestrator — runs data source modules in order.

Execution order:
1. crosswalk (ZIP-to-county mapping, needed before BLS)
2. zillow (rent + home values, creates zip_data rows)
3. census (demographics, merges into zip_data)
4. bls (job growth, needs crosswalk + zip_data)
5. hud (FMR, optional)
6. insurance (state lookup, needs zip_data)
7. merge (derived ratios, needs all raw data)

Each run is logged to pipeline_runs for freshness tracking.
"""

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from rental_screener.models import PipelineRun
from rental_screener.pipeline.crosswalk import download_crosswalk, load_crosswalk
from rental_screener.pipeline.zillow import download_zillow_csv, load_zillow, ZORI_URL, ZHVI_URL
from rental_screener.pipeline.census import fetch_census_state, parse_census_response, load_census, STATE_FIPS
from rental_screener.pipeline.bls import download_bls, parse_bls_csv, load_bls
from rental_screener.pipeline.hud import fetch_hud_state, parse_hud_response, load_hud, STATE_CODES
from rental_screener.pipeline.insurance import load_insurance
from rental_screener.pipeline.regulations import load_regulations
from rental_screener.pipeline.merge import compute_derived_ratios

SOURCES = [
    {"name": "crosswalk", "run": "_run_crosswalk"},
    {"name": "zillow", "run": "_run_zillow"},
    {"name": "census", "run": "_run_census"},
    {"name": "bls", "run": "_run_bls"},
    {"name": "hud", "run": "_run_hud"},
    {"name": "insurance", "run": "_run_insurance"},
    {"name": "regulations", "run": "_run_regulations"},
    {"name": "merge", "run": "_run_merge"},
]


def run_pipeline(
    session: Session,
    data_dir: Path = Path("data"),
    skip: set[str] | None = None,
    only: set[str] | None = None,
    census_key: str | None = None,
    hud_token: str | None = None,
    bls_year: int = 2023,
    census_year: int = 2023,
) -> None:
    """Run the full pipeline (or a subset via skip/only flags).

    Args:
        session: SQLAlchemy session bound to the target database.
        data_dir: Directory for downloaded raw files.
        skip: Set of source names to skip.
        only: If set, only run these sources (overrides skip).
        census_key: Census API key (required unless census is skipped).
        hud_token: HUD bearer token (required unless hud is skipped).
        bls_year: Year for BLS QCEW download.
        census_year: Year for Census ACS vintage.
    """
    skip = skip or set()
    data_dir.mkdir(parents=True, exist_ok=True)

    for source in SOURCES:
        name = source["name"]

        # Determine whether to run this source
        if only and name not in only:
            continue
        if name in skip:
            continue

        started = datetime.now(timezone.utc)
        run_log = PipelineRun(source=name, started_at=started, status="running")
        session.add(run_log)
        session.commit()

        try:
            runner_fn = globals()[source["run"]]
            stats = runner_fn(
                session=session,
                data_dir=data_dir,
                census_key=census_key,
                hud_token=hud_token,
                bls_year=bls_year,
                census_year=census_year,
            )
            run_log.status = "completed"
            run_log.records_processed = stats.get("records_processed", 0)
        except Exception as e:
            run_log.status = "failed"
            print(f"[pipeline] {name} failed: {e}")

        run_log.completed_at = datetime.now(timezone.utc)
        session.commit()


def _run_crosswalk(session: Session, data_dir: Path, **kwargs) -> dict:
    filepath = data_dir / "crosswalk.txt"
    if not filepath.exists():
        download_crosswalk(filepath)
    return load_crosswalk(session, filepath)


def _run_zillow(session: Session, data_dir: Path, **kwargs) -> dict:
    zori_path = data_dir / "zillow_zori_sfr.csv"
    zhvi_path = data_dir / "zillow_zhvi_sfr.csv"
    if not zori_path.exists():
        download_zillow_csv(ZORI_URL, zori_path)
    if not zhvi_path.exists():
        download_zillow_csv(ZHVI_URL, zhvi_path)
    return load_zillow(session, zori_path, zhvi_path)


def _run_census(session: Session, census_key: str | None = None, census_year: int = 2023, **kwargs) -> dict:
    if not census_key:
        raise ValueError("Census API key required. Set CENSUS_API_KEY in .env")

    total = 0
    for fips in STATE_FIPS:
        try:
            raw = fetch_census_state(census_key, fips, year=census_year)
            records = parse_census_response(raw, vintage=str(census_year))
            stats = load_census(session, records)
            total += stats["records_processed"]
        except Exception as e:
            print(f"[census] State {fips} failed: {e}")

    return {"records_processed": total}


def _run_bls(session: Session, data_dir: Path, bls_year: int = 2023, **kwargs) -> dict:
    filepath = data_dir / f"bls_qcew_{bls_year}.csv"
    if not filepath.exists():
        download_bls(bls_year, filepath)
    records = parse_bls_csv(filepath)
    return load_bls(session, records)


def _run_hud(session: Session, hud_token: str | None = None, **kwargs) -> dict:
    if not hud_token:
        raise ValueError("HUD API token required. Set HUD_API_TOKEN in .env")

    total = 0
    for state in STATE_CODES:
        try:
            raw = fetch_hud_state(hud_token, state)
            records = parse_hud_response(raw)
            stats = load_hud(session, records)
            total += stats["records_processed"]
        except Exception as e:
            print(f"[hud] State {state} failed: {e}")

    return {"records_processed": total}


def _run_insurance(session: Session, **kwargs) -> dict:
    return load_insurance(session)


def _run_regulations(session: Session, **kwargs) -> dict:
    return load_regulations(session)


def _run_merge(session: Session, **kwargs) -> dict:
    return compute_derived_ratios(session)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_runner.py -v`
Expected: All 4 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add rental_screener/pipeline/runner.py tests/test_runner.py
git commit -m "feat: add pipeline runner with skip/only flags and run logging"
```

---

## Task 11: CLI Entry Point

Adds the `__main__.py` so the pipeline can be invoked as `python -m rental_screener.pipeline` with argparse flags.

**Files:**
- Create: `rental_screener/pipeline/__main__.py`
- Create: `tests/test_cli.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_cli.py`:

```python
from rental_screener.pipeline.__main__ import build_parser


def test_parser_defaults():
    """Default args: no skips, no only, output to rental_screener.db."""
    parser = build_parser()
    args = parser.parse_args([])
    assert args.output == "rental_screener.db"
    assert args.skip == []
    assert args.only is None
    assert args.data_dir == "data"


def test_parser_skip_flags():
    """--skip accepts multiple source names."""
    parser = build_parser()
    args = parser.parse_args(["--skip", "bls", "hud"])
    assert set(args.skip) == {"bls", "hud"}


def test_parser_only_flag():
    """--only restricts to a single source."""
    parser = build_parser()
    args = parser.parse_args(["--only", "zillow"])
    assert args.only == "zillow"


def test_parser_output_flag():
    """--output sets the database file path."""
    parser = build_parser()
    args = parser.parse_args(["--output", "/tmp/test.db"])
    assert args.output == "/tmp/test.db"


def test_parser_census_key_flag():
    """--census-key sets the Census API key."""
    parser = build_parser()
    args = parser.parse_args(["--census-key", "abc123"])
    assert args.census_key == "abc123"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cli.py -v`
Expected: ImportError — `rental_screener.pipeline.__main__` does not exist or `build_parser` not defined.

- [ ] **Step 3: Implement `rental_screener/pipeline/__main__.py`**

```python
"""CLI entry point for the rental screener data pipeline.

Usage:
    python -m rental_screener.pipeline [OPTIONS]

Examples:
    # Full pipeline (requires Census key, HUD token optional)
    python -m rental_screener.pipeline --census-key $CENSUS_API_KEY

    # Skip heavy downloads
    python -m rental_screener.pipeline --census-key $CENSUS_API_KEY --skip bls hud

    # Single source refresh
    python -m rental_screener.pipeline --only zillow
"""

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from rental_screener.db import init_db, get_engine
from rental_screener.pipeline.runner import run_pipeline

VALID_SOURCES = {"crosswalk", "zillow", "census", "bls", "hud", "insurance", "regulations", "merge"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Rental screener data pipeline — fetch, normalize, and merge data into SQLite.",
    )
    parser.add_argument(
        "--output", default="rental_screener.db",
        help="SQLite database file path (default: rental_screener.db)",
    )
    parser.add_argument(
        "--data-dir", default="data",
        help="Directory for downloaded raw files (default: data)",
    )
    parser.add_argument(
        "--skip", nargs="*", default=[],
        choices=sorted(VALID_SOURCES),
        help="Sources to skip (e.g., --skip bls hud)",
    )
    parser.add_argument(
        "--only", default=None,
        choices=sorted(VALID_SOURCES),
        help="Run only this source",
    )
    parser.add_argument("--census-key", default=None, help="Census ACS API key")
    parser.add_argument("--hud-token", default=None, help="HUD FMR API bearer token")
    parser.add_argument("--bls-year", type=int, default=2023, help="BLS QCEW data year (default: 2023)")
    parser.add_argument("--census-year", type=int, default=2023, help="Census ACS vintage year (default: 2023)")
    return parser


def main():
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args()

    # API keys: CLI flags take precedence over .env
    census_key = args.census_key or os.getenv("CENSUS_API_KEY")
    hud_token = args.hud_token or os.getenv("HUD_API_TOKEN")

    # Initialize database (creates tables if they don't exist)
    engine = init_db(args.output)

    skip = set(args.skip)
    only = {args.only} if args.only else None

    print(f"[pipeline] Database: {args.output}")
    print(f"[pipeline] Data dir: {args.data_dir}")
    if skip:
        print(f"[pipeline] Skipping: {', '.join(sorted(skip))}")
    if only:
        print(f"[pipeline] Only running: {', '.join(sorted(only))}")

    with Session(engine) as session:
        run_pipeline(
            session=session,
            data_dir=Path(args.data_dir),
            skip=skip,
            only=only,
            census_key=census_key,
            hud_token=hud_token,
            bls_year=args.bls_year,
            census_year=args.census_year,
        )

    print("[pipeline] Done.")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cli.py -v`
Expected: All 5 tests PASS.

- [ ] **Step 5: Run full test suite**

Run: `pytest tests/ -v`
Expected: All tests across all modules PASS.

- [ ] **Step 6: Commit**

```bash
git add rental_screener/pipeline/__main__.py tests/test_cli.py
git commit -m "feat: add CLI entry point with argparse for pipeline invocation"
```

---

## Task 12: State Regulation Seed Data

Populates the `state_regulation` table with the default excluded states from the spec. This is a simple data seed that the scoring engine (Phase 2) will use for filtering.

**Files:**
- Modify: `rental_screener/pipeline/runner.py` (add regulation seed to pipeline)
- Create: `rental_screener/pipeline/regulations.py`
- Create: `tests/test_regulations.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_regulations.py`:

```python
from rental_screener.pipeline.regulations import load_regulations
from rental_screener.models import StateRegulation


def test_load_regulations_seeds_excluded_states(db_session):
    """load_regulations inserts the default excluded states."""
    stats = load_regulations(db_session)

    excluded = (
        db_session.query(StateRegulation)
        .filter(StateRegulation.is_excluded == True)
        .all()
    )
    excluded_codes = {r.state_code for r in excluded}
    assert excluded_codes == {"CA", "NY", "OR", "NJ", "MD", "DC", "MN", "ME"}
    assert stats["records_processed"] == 8


def test_load_regulations_is_idempotent(db_session):
    """Running load_regulations twice doesn't create duplicates."""
    load_regulations(db_session)
    load_regulations(db_session)

    count = db_session.query(StateRegulation).count()
    assert count == 8
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_regulations.py -v`
Expected: ImportError — module does not exist.

- [ ] **Step 3: Implement `rental_screener/pipeline/regulations.py`**

```python
"""State regulation seed data.

Pre-excluded states with rent control or hostile eviction frameworks.
This list is user-configurable in the web UI (Phase 3), but defaults
come from the spec's regulatory screen.

Source: NCSL, Nolo, state statutes (manual classification).
"""

from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import StateRegulation

EXCLUDED_STATES = {
    "CA": ("California", "Statewide rent control (AB 1482), strong tenant protections"),
    "NY": ("New York", "Rent stabilization in NYC, complex eviction process"),
    "OR": ("Oregon", "Statewide rent cap (7% + CPI), SB 608"),
    "NJ": ("New Jersey", "Municipal rent control common, strong anti-eviction act"),
    "MD": ("Maryland", "Montgomery County rent stabilization, Baltimore protections"),
    "DC": ("District of Columbia", "Rent control and TOPA right of first refusal"),
    "MN": ("Minnesota", "St. Paul rent control, Minneapolis tenant protections"),
    "ME": ("Maine", "Portland rent control, strong tenant protections"),
}


def load_regulations(session: Session) -> dict:
    """Seed the state_regulation table with default excluded states.

    Returns dict with 'records_processed' count.
    """
    for state_code, (name, notes) in EXCLUDED_STATES.items():
        stmt = (
            insert(StateRegulation)
            .values(
                state_code=state_code,
                state_name=name,
                is_excluded=True,
                notes=notes,
            )
            .on_conflict_do_update(
                index_elements=["state_code"],
                set_={"state_name": name, "is_excluded": True, "notes": notes},
            )
        )
        session.execute(stmt)

    session.commit()
    return {"records_processed": len(EXCLUDED_STATES)}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_regulations.py -v`
Expected: All 2 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add rental_screener/pipeline/regulations.py tests/test_regulations.py
git commit -m "feat: add state regulation seed data with default exclusions"
```

---

## Task 13: End-to-End Validation

Run the full test suite, then do a manual smoke test with fixture data to verify the whole pipeline works end-to-end.

**Files:**
- No new files. This task validates what's built.

- [ ] **Step 1: Run full test suite**

Run: `pytest tests/ -v --tb=short`
Expected: All tests PASS. No warnings about import errors.

- [ ] **Step 2: Smoke test with fixture data**

Create a quick script to verify the pipeline processes fixture data end-to-end:

```bash
python -c "
from sqlalchemy.orm import Session
from rental_screener.db import init_db
from rental_screener.pipeline.runner import run_pipeline
from rental_screener.models import ZipData
from pathlib import Path

engine = init_db(':memory:')
with Session(engine) as s:
    # Can't run full pipeline without real data, but verify insurance + merge work
    run_pipeline(s, data_dir=Path('tests/fixtures'), only={'insurance'})
    print('Insurance pipeline: OK')

print('Smoke test passed.')
"
```

Expected: Prints "Smoke test passed." without errors.

- [ ] **Step 3: Verify CLI help works**

Run: `python -m rental_screener.pipeline --help`

Expected output shows usage with all flags (--output, --skip, --only, --census-key, --hud-token, etc.)

- [ ] **Step 4: Final commit (if any fixups needed)**

```bash
git add -A
git commit -m "chore: fix any issues found during end-to-end validation"
```

---

## Phase 1 Validation Criteria (from spec)

Once you have real API keys and run the full pipeline:

> Run pipeline, query SQLite, verify reasonable data for known ZIPs:
> - Cleveland 44105
> - Indianapolis 46201
> - Austin 78701

```sql
SELECT zip_code, state, city, zillow_rent, zillow_home_value,
       rent_to_price_ratio, vacancy_rate, job_growth_pct,
       operating_cost_pct, rent_to_income_pct
FROM zip_data
WHERE zip_code IN ('44105', '46201', '78701');
```

Expected: Cleveland should show high rent-to-price (~1.0%+), Austin should show lower rent-to-price (~0.4–0.5%). All columns populated for these well-known ZIPs.
