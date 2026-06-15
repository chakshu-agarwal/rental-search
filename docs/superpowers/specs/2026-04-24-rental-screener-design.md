# Rental Property Investment Screener — Design Spec

## Context

An individual investor managing remotely from the Bay Area needs a data-driven tool to identify U.S. ZIP codes with high rental property investment potential, optimizing for both cash-on-cash return and medium-to-long-term appreciation. The tool should programmatically pull data from public APIs, score ZIP codes against configurable target ranges, and surface a ranked list of investment candidates.

Target property types: Single-family homes (SFR) and small multi-family (2–4 units).

A comprehensive project document (`RENTAL_SCREENER_PROJECT_DOCS.md`) already exists with research on the 7-layer screening model, scoring mechanics, data sources, and API details. This spec translates that research into a buildable design.

---

## Architecture

**Monolithic Python application** running on localhost:

- **FastAPI** backend serving Jinja2 templates with HTMX for interactivity
- **SQLite** database for storing merged data from all pipeline sources
- **Python data pipeline** (CLI) that fetches, normalizes, and merges data from multiple sources
- **Real-time scoring engine** — raw data stored in DB, scores computed on-demand when user adjusts weights/ranges

No CORS concerns (localhost), no separate frontend build step, no serverless functions. One `python` command runs the app.

```
┌─────────────────────────────────────────────────┐
│              LOCALHOST WEB APP                    │
│  FastAPI + Jinja2 + HTMX + vanilla JS           │
│  - Serves UI templates                           │
│  - Scoring engine (band scoring, weights)        │
│  - API endpoints for re-scoring via HTMX         │
│  - SQLite reads for raw data                     │
└──────────────────┬──────────────────────────────┘
                   │ reads from
┌──────────────────▼──────────────────────────────┐
│              SQLite DATABASE                      │
│  - zip_data (merged raw data per ZIP)            │
│  - hud_fmr (bedroom-level FMR)                  │
│  - zip_county (crosswalk)                        │
│  - state_regulation (exclusion list)             │
│  - pipeline_runs (freshness tracking)            │
└──────────────────▲──────────────────────────────┘
                   │ writes to
┌──────────────────┴──────────────────────────────┐
│              DATA PIPELINE (CLI)                 │
│  python -m rental_screener.pipeline              │
│  - Zillow CSV download (ZORI-SFR, ZHVI-SFR)     │
│  - Census ACS API (state-by-state)               │
│  - BLS QCEW bulk download                        │
│  - HUD FMR API (optional, needs token)           │
│  - State insurance lookup (hardcoded)            │
│  - ZIP-to-county crosswalk                       │
└─────────────────────────────────────────────────┘
```

---

## Project Structure

```
rental-screener/
├── rental_screener/
│   ├── __init__.py
│   ├── app.py                 # FastAPI app, routes, template rendering
│   ├── config.py              # Default weights, ranges, excluded states
│   ├── models.py              # SQLAlchemy models + Pydantic schemas
│   ├── scoring.py             # Band scoring engine (pure functions)
│   ├── pipeline/
│   │   ├── __init__.py
│   │   ├── runner.py          # Orchestrator — runs sources in sequence
│   │   ├── census.py          # Census ACS fetcher (state-by-state)
│   │   ├── zillow.py          # Zillow SFR CSV downloader/parser
│   │   ├── bls.py             # BLS QCEW bulk CSV fetcher
│   │   ├── hud.py             # HUD FMR API fetcher (optional)
│   │   ├── crosswalk.py       # ZIP-to-county mapping from Census
│   │   └── insurance.py       # State-level insurance averages (lookup)
│   ├── templates/
│   │   ├── base.html          # Base template with nav, HTMX CDN
│   │   ├── index.html         # Main page: controls + ranked table
│   │   ├── detail.html        # ZIP detail view
│   │   └── partials/
│   │       ├── results_table.html   # HTMX fragment for re-ranked table
│   │       └── zip_detail.html      # HTMX fragment for ZIP lookup
│   └── static/
│       ├── style.css
│       └── app.js             # Slider logic, HTMX config
├── data/                      # Downloaded raw files (gitignored)
├── rental_screener.db         # SQLite database (gitignored)
├── .env                       # API keys (gitignored)
├── .gitignore
├── pyproject.toml
├── RENTAL_SCREENER_PROJECT_DOCS.md
└── docs/
    └── superpowers/
        └── specs/
            └── this file
```

**Key dependencies:** FastAPI, uvicorn, SQLAlchemy, Jinja2, HTMX (CDN), pandas, httpx, python-dotenv.

---

## Data Model

### `zip_data` — Core table (merged from all pipeline sources)

```sql
CREATE TABLE zip_data (
    zip_code TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    city TEXT,
    county_fips TEXT,

    -- Census ACS raw fields
    population INTEGER,
    population_prev INTEGER,       -- Previous vintage for growth calc
    median_income REAL,
    median_rent REAL,              -- Census B25064
    median_home_value REAL,        -- Census B25077
    total_housing_units INTEGER,
    vacant_units INTEGER,
    owner_occupied INTEGER,
    renter_occupied INTEGER,
    units_2_to_4 INTEGER,          -- Census B25024 (2-unit + 3-4 unit structures)
    total_structures INTEGER,      -- For computing small MF %

    -- Zillow SFR-specific fields (more current than Census)
    zillow_rent REAL,              -- ZORI-SFR monthly
    zillow_home_value REAL,        -- ZHVI-SFR

    -- BLS QCEW (county-level, mapped via crosswalk)
    job_growth_pct REAL,

    -- Operating cost inputs
    insurance_annual REAL,         -- State average from lookup table

    -- Pre-computed ratios (derived from raw fields during pipeline merge)
    vacancy_rate REAL,             -- vacant / total_housing_units
    rent_to_price_ratio REAL,      -- Zillow preferred: (zillow_rent * 12) / zillow_home_value * 100
    rent_to_income_pct REAL,       -- (best_annual_rent / median_income) * 100
    population_growth_pct REAL,    -- (pop - pop_prev) / pop_prev * 100
    operating_cost_pct REAL,       -- (tax + insurance + 1% maint) / annual_rent * 100
    small_mf_pct REAL,             -- units_2_to_4 / total_structures * 100

    -- Metadata
    data_updated_at TIMESTAMP,
    census_vintage TEXT,
    zillow_month TEXT
);
```

### `hud_fmr` — Bedroom-level Fair Market Rents

```sql
CREATE TABLE hud_fmr (
    zip_code TEXT,
    fiscal_year INTEGER,
    br0 REAL,
    br1 REAL,
    br2 REAL,
    br3 REAL,
    br4 REAL,
    smallarea_status BOOLEAN,
    PRIMARY KEY (zip_code, fiscal_year)
);
```

### `zip_county` — ZIP-to-county crosswalk

```sql
CREATE TABLE zip_county (
    zip_code TEXT,
    county_fips TEXT,
    is_primary BOOLEAN,
    PRIMARY KEY (zip_code, county_fips)
);
```

### `state_regulation` — Regulatory exclusions

```sql
CREATE TABLE state_regulation (
    state_code TEXT PRIMARY KEY,
    state_name TEXT,
    is_excluded BOOLEAN DEFAULT FALSE,
    notes TEXT
);
```

### `pipeline_runs` — Freshness tracking

```sql
CREATE TABLE pipeline_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    records_processed INTEGER,
    status TEXT
);
```

---

## Data Pipeline

The pipeline runs as a CLI command. Each source is a separate module that can be run independently or skipped.

### Pipeline Flow

```
1. ZIP-to-county crosswalk (one-time, ~33K mappings)
   Source: Census ZCTA-to-county relationship file
       ↓
2. Zillow SFR CSVs (ZORI-SFR + ZHVI-SFR)
   Download from files.zillowstatic.com, parse with pandas
   Extract latest month per ZIP, compute rent_to_price_ratio
       ↓
3. Census ACS (state-by-state, ~42 states after regulatory filter)
   Query 10+ variables per state for all ZCTAs via REST API
   Compute vacancy_rate, population_growth, rent_to_income, small_mf_pct
       ↓
4. BLS QCEW (annual single file, ~200MB)
   Download bulk CSV, filter: all-industries, county-level
   Extract YoY employment change per county
   Map to ZIPs via crosswalk
       ↓
5. HUD FMR (optional — requires HUD API token)
   Fetch per-state from HUD API, store bedroom-level data
       ↓
6. State insurance averages (hardcoded lookup table)
   Compute operating_cost_pct per ZIP
       ↓
7. Merge all sources into zip_data table
   Zillow preferred for rent/price, Census as fallback
   Log pipeline run to pipeline_runs
```

### CLI Interface

```bash
# Full pipeline
python -m rental_screener.pipeline \
  --census-key $CENSUS_API_KEY \
  --hud-token $HUD_API_TOKEN \
  --output rental_screener.db

# Skip heavy/optional sources
python -m rental_screener.pipeline \
  --census-key $CENSUS_API_KEY \
  --skip-bls --skip-hud \
  --output rental_screener.db

# Single source refresh
python -m rental_screener.pipeline --only zillow --output rental_screener.db
```

### Data Source Details

| Source | Auth | Size | Granularity | Update Freq |
|--------|------|------|-------------|-------------|
| Zillow ZORI-SFR + ZHVI-SFR | None | ~5-10MB each | ZIP | Monthly |
| Census ACS | Free API key | ~42 API calls | ZCTA | Annually |
| BLS QCEW | None | ~200MB bulk | County | Quarterly |
| HUD FMR | Bearer token | API calls | ZIP/Metro | Annually |
| Insurance lookup | None (hardcoded) | N/A | State | Manual |
| ZIP-county crosswalk | None | ~1MB | ZIP→County | One-time |

### Zillow SFR-Specific Files

The pipeline uses **SFR-specific** Zillow files (not the "all homes" aggregate) to ensure apples-to-apples rent-to-price comparison for the target property type:

- ZHVI-SFR: `Zip_zhvi_uc_sfr_tier_0.33_0.67_sm_sa_month.csv`
- ZORI-SFR: `Zip_zori_uc_sfr_sm_month.csv`

Fallback to Census median rent/value for ZIPs without Zillow SFR coverage.

### Key Design Decisions

- **Idempotent**: Running the pipeline twice upserts; no duplicates.
- **Incremental**: Each source works independently. If Census fails, Zillow data remains.
- **Zillow preferred over Census for rent/price**: Zillow updates monthly, Census lags 2-3 years.
- **BLS is county-level**: Mapped to ZIPs via Census crosswalk (primary county by area overlap).

---

## Scoring Engine

### Scored Variables

| # | Variable | Default Weight | Ideal Range | Score Range | Source |
|---|----------|---------------|-------------|-------------|--------|
| 1 | Rent-to-Price Ratio (%) | 25 | 0.8–1.0 | 0.3–1.6 | Zillow SFR |
| 2 | Job Growth YoY (%) | 18 | 2–5 | -2–6 | BLS QCEW |
| 3 | Vacancy Rate (%) | 14 | 3–5 | 1–14 | Census ACS |
| 4 | Operating Cost (% of rent) | 12 | 20–38 | 15–60 | Census + lookup |
| 5 | Rent-to-Income (%) | 7 | 18–27 | 12–40 | Census + Zillow |
| 6 | Population Growth (%) | 6 | 0.5–3 | -2–4 | Census ACS |
| 7 | Small MF Housing Stock (%) | **0*** | 8–20 | 0–40 | Census ACS |
| 8 | Section 8 Viability (FMR/market) | **0*** | 0.85–1.1 | 0.5–1.5 | HUD FMR + Zillow |

*Default weight 0 = disabled. User can enable via weight slider.*

### Pre-Scoring Filters (binary, applied before scoring)

- **Regulatory exclusion**: Configurable state list (default: CA, NY, OR, NJ, MD, DC, MN, ME)
- **Price budget**: Min/max home value (user sets budget range)

### Band Scoring Logic

```python
def band_score(value, ideal_min, ideal_max, score_min, score_max):
    if value is None:
        return None  # excluded from weighted average
    if ideal_min <= value <= ideal_max:
        return 100.0
    elif value < ideal_min:
        return max(0, 100 * (1 - (ideal_min - value) / (ideal_min - score_min)))
    else:
        return max(0, 100 * (1 - (value - ideal_max) / (score_max - ideal_max)))
```

### Composite Score

```
compositeScore = Σ(score_i × weight_i) / Σ(weight_i)
```

Only variables with non-None scores and non-zero weights participate. Score always 0–100.

### Missing Data Handling

If a ZIP lacks data for a variable, that variable is excluded from the weighted average. A **data completeness indicator** (e.g., "5/6 variables") shows coverage per ZIP.

---

## Display-Only Context Metrics

These appear in the detail view but are NOT scored:

| Metric | Source | Purpose |
|--------|--------|---------|
| Rent confidence | Zillow vs HUD FMR | Gap between Zillow rent and FMR 3BR. <15% = strong alignment |
| HUD FMR by bedroom | HUD API | 0BR through 4BR rent benchmarks |
| Renter % | Census ACS | Share of housing that's renter-occupied |
| Median income | Census ACS | Raw income level for context |
| Median home value / rent | Zillow + Census | Raw dollar amounts |

---

## Frontend / UI

### Tech Stack

- Jinja2 templates served by FastAPI
- HTMX (CDN) for partial page updates without full reloads
- Vanilla JavaScript for slider interactions
- CSS (custom, dark theme as shown in mockups)

### Main Page Layout

Two-panel layout:

- **Top bar**: ZIP search field + budget min/max inputs + state exclusion checkboxes
- **Left panel** (280px, collapsible): Scoring controls — weight slider + dual-thumb range slider per variable. Optional variables collapsed by default (weight 0).
- **Right panel** (flex): Ranked results table — columns: Rank, ZIP, City, State, Composite Score, R/P%, Vacancy, Jobs, OpCost, Price, Data Completeness. Sortable by clicking column headers.
- **Footer**: Data freshness timestamps per source.

### Detail View

Shown when user clicks a table row or searches for a specific ZIP:

- **Score hero**: Circular progress ring with composite score, rank, assessment label
- **Score breakdown**: Horizontal bar chart per variable with score value, actual data value, and context note
- **Rent confidence panel**: Side-by-side Zillow vs FMR comparison with gap percentage
- **HUD FMR breakdown**: 0BR–4BR cards
- **Section 8 viability**: FMR/market ratio with viable/not viable indicator
- **Operating cost detail**: Line-item breakdown (tax, insurance, maintenance, total as % of rent)
- **Market context**: Grid of demographic metrics (population, median income, renter %, small MF %)

### HTMX Interactions

- Slider changes → `GET /api/scores?w_rtp=25&w_jobs=18&...` → server re-scores all ZIPs → returns HTML table fragment → HTMX swaps table body
- ZIP search → `GET /api/zip/{code}` → returns detail view fragment
- Budget filter → re-filters before scoring
- State checkboxes → re-filters before scoring

### Mockups

Visual mockups were reviewed and approved in the brainstorming session. Files in `.superpowers/brainstorm/` for reference:
- `main-layout.html` — Main page with controls + ranked table
- `detail-view.html` — ZIP detail view with score breakdown

---

## Build Phases

### Phase 1: Data Pipeline

Build the CLI pipeline that populates SQLite with raw data from all sources.

**Deliverables:**
- Pipeline modules for each data source (Zillow, Census, BLS, HUD, crosswalk, insurance)
- SQLite schema creation
- CLI interface with skip/only flags
- `.env` support for API keys

**Validation:** Run pipeline, query SQLite, verify reasonable data for known ZIPs (Cleveland 44105, Indianapolis 46201, Austin 78701).

### Phase 2: Scoring Engine + API

Build the scoring engine and FastAPI endpoints.

**Deliverables:**
- `scoring.py` with band scoring + composite score functions
- FastAPI routes: `GET /`, `GET /zip/{code}`, `GET /api/scores`, `GET /api/zip/{code}`
- `config.py` with default weights, ranges, state exclusions
- JSON API responses for testing before UI

**Validation:** `curl localhost:8000/api/scores` returns ranked JSON. Adjust weight params, verify re-ranking.

### Phase 3: Web Frontend

Build the Jinja2 + HTMX frontend.

**Deliverables:**
- Templates: base, index (controls + table), detail view
- HTMX partials for re-scoring and ZIP lookup
- Slider controls with live re-ranking
- Budget filter and state exclusion checkboxes
- Dark theme CSS per mockups

**Validation:** Open browser, see ranked table. Adjust sliders, table re-ranks. Search ZIP, see detail view. Set budget filter, results narrow.

---

## API Keys Required

| Service | Registration URL | Type |
|---------|-----------------|------|
| Census ACS | https://api.census.gov/data/key_signup.html | Instant, free |
| HUD FMR | https://www.huduser.gov/hudapi/public/register | 1-2 days, free |
| FRED (optional) | https://fred.stlouisfed.org/docs/api/api_key.html | Instant, free |

Keys stored in `.env` file (gitignored). Pipeline reads via python-dotenv.
