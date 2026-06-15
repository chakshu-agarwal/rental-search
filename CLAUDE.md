# Rental Property Investment Screener

## Quick Start

```bash
# Set up (use Python 3.11+ — 3.12 recommended)
cd rental-search
python3.12 -m venv .venv312
source .venv312/bin/activate
pip install -e ".[dev]"

# Add API keys to .env (see .env.example)
# Census key: https://api.census.gov/data/key_signup.html (instant, free)
# HUD token: https://www.huduser.gov/hudapi/public/register (1-2 days, free)

# Run pipeline (populates SQLite DB — takes ~12-15 min)
python -m rental_screener.pipeline

# Start server
uvicorn rental_screener.app:app --reload

# Run tests
pytest tests/ -v
```

## Architecture

Monolithic Python app: FastAPI backend + Jinja2/HTMX frontend + SQLite DB.

- **Pipeline CLI** (`python -m rental_screener.pipeline`): fetches from 9 data sources, normalizes, stores in SQLite
- **Scoring engine** (`scoring.py`): band scoring with configurable weights and ranges
- **Web app** (`app.py`): serves homepage (`/`), screener (`/screener`), map (`/map`), and JSON API (`/api/scores`, `/api/zip/{code}`, `/api/map-data`)
- **Templates**: HTMX partials for live re-scoring without page reload

## Key Design Decisions

- **Band scoring for all variables** — single `band_score()` function. Values in [ideal_min, ideal_max] score 100, decay linearly to 0 at [score_min, score_max]. "Higher is better" variables use wide ideal ranges instead of a separate linear function.
- **Price priority: Redfin > Zillow > Census** — Redfin uses actual MLS closed sales, Zillow ZHVI is model-based Zestimate averages (lags market by ~20%), Census is 5-year average. Source tracked via `price_source` field.
- **Rent data: Zillow > Census** — ZORI tracks actual asking rents from Zillow listings (repeat-rent methodology, 3-month smoothed). Not based on Zestimates. Census median rent is 5-year average fallback. Source tracked via `rtp_source` field.
- **Rental vacancy (not total vacancy)** in scoring — Census B25004_002E tracks units specifically "vacant for rent," not all vacant units (which includes for-sale, seasonal, other).
- **Market Health narrative** — explains composite score in plain language + adds Redfin real-time context (DOM, supply trends, sale-to-list). NOT a separate scoring system — reuses the composite score and adds context.
- **Minimum market size filter** — Default: Redfin sold >= 5 AND renters >= 200 AND population >= 5000. Ensures viable, liquid markets with reliable data.
- **Continental US only** — AK, HI, PR, VI, GU, AS, MP always excluded.
- **URL param persistence** — All slider/filter settings encoded in URL via `history.replaceState`. Settings carry between screener and map pages and survive refresh.

## Scoring Variables (7 scored + 2 context)

| # | Variable | Weight | Ideal Range | Score Range | db_field |
|---|----------|--------|-------------|-------------|----------|
| 1 | Rent-to-Price Ratio (%) | 20 | 0.8–2.0 | 0.3–2.5 | rent_to_price_ratio |
| 2 | Rental Vacancy Rate (%) | 14 | 3–5 | 1–14 | rental_vacancy_rate |
| 3 | Home Value Appreciation 10yr (%) | 12 | 3–10 | -5–20 | appreciation_10yr |
| 4 | Operating Cost (% of rent) | 12 | 20–38 | 15–60 | operating_cost_pct |
| 5 | Job Growth YoY (%) | 10 | 2–5 | -2–8 | job_growth_pct |
| 6 | Rent-to-Income (%) | 10 | 18–27 | 12–40 | rent_to_income_pct |
| 7 | Population Growth (%) | 8 | 0.5–6 | -2–10 | population_growth_pct |
| — | Small MF Stock (%) | 0 | 8–20 | 0–40 | small_mf_pct |
| — | Section 8 Viability | 0 | 0.85–1.1 | 0.5–1.5 | computed on-the-fly |

Variables with weight 0 are context-only (shown in detail view, not in scoring controls panel).

## Data Sources

| Source | Module | Auth | Size | Freq | Key Limitation |
|--------|--------|------|------|------|----------------|
| Redfin market tracker | redfin.py | None | 1.5GB TSV | Weekly | MLS coverage only (no FSBO) |
| Zillow ZORI (rent) | zillow.py | None | ~5MB CSV | Monthly | Asking rent, not executed rent. SFR+Condo+MFR blend. |
| Zillow ZHVI (value) | zillow.py | None | ~10MB CSV | Monthly | Model-based, lags market ~20%. Used for appreciation. |
| Census ACS 2024 | census.py | Free API key | API | Annual | 5-year rolling average (2020-2024). No 1-year at ZCTA level. |
| BLS QCEW 2024 | bls.py | None | ~70MB ZIP | Annual | County-level mapped to ZIPs. ~6 month publication lag. |
| HUD FMR | hud.py | Free token | API | Annual | Two-step fetch: state→metro for ZIP-level small-area data. |
| Insurance/Tax | insurance.py | None | Hardcoded | Manual | State-level averages (Tax Foundation, NAIC/III). |

## DB Schema

SQLite at `rental_screener.db`. **Delete and re-run pipeline for schema changes** — `create_all()` doesn't add columns to existing tables. The DB is a cache of pipeline output; no user data is stored.

Key tables: `zip_data` (main, ~33K rows), `redfin_property_types` (~77K rows), `hud_fmr` (~35K rows), `zip_county` (~48K rows), `state_regulation`, `pipeline_runs`.

## Pipeline

```bash
python -m rental_screener.pipeline --help
python -m rental_screener.pipeline                     # Full run (~12-15 min)
python -m rental_screener.pipeline --skip redfin hud   # Skip slow sources
python -m rental_screener.pipeline --only zillow        # Single source refresh
python -m rental_screener.pipeline --only merge         # Re-compute derived ratios
```

Order: crosswalk → redfin → zillow → census (2023 prev + 2024 primary) → bls → hud → insurance → regulations → merge

Cached files in `data/` — pipeline skips download if file exists. Delete file to force re-download. Exception: `data/zip_coords.csv` is committed to git (static ZIP-code lat/lng reference data, ~900KB, required for the map view). All other `data/` files are gitignored.

## File Structure

```
rental_screener/
├── app.py                 # FastAPI routes, Market Health narrative, template rendering
├── config.py              # 9 scoring variables, weights, ranges, excluded/continental states
├── scoring.py             # band_score(), composite_score(), score_zip() — pure functions
├── models.py              # SQLAlchemy models (ZipData, HudFmr, RedfenPropertyType, etc.)
├── db.py                  # Engine factory, init_db
├── pipeline/
│   ├── __main__.py        # CLI entry point (argparse)
│   ├── runner.py          # Orchestrator with skip/only flags, pipeline_runs logging
│   ├── redfin.py          # 1.5GB TSV: All Residential + SFR/MF/TH/Condo breakdowns
│   ├── zillow.py          # ZORI + ZHVI with 5yr/10yr appreciation from time-series
│   ├── census.py          # ACS national ZCTA query, FIPS→state mapping, rental vacancy
│   ├── bls.py             # QCEW bulk CSV, county→ZIP job growth mapping
│   ├── hud.py             # Two-step fetch (state→metro for small-area FMR)
│   ├── insurance.py       # State insurance premiums + property tax rates
│   ├── crosswalk.py       # ZIP-to-county mapping from Census relationship file
│   ├── regulations.py     # Default excluded states (8 rent-control states)
│   └── merge.py           # Derived ratios, price priority, rental vacancy computation
├── templates/
│   ├── home.html          # Homepage: scoring methodology, variable cards, data disclosures
│   ├── index.html         # Screener: filter bar, controls panel, results table, detail panel
│   ├── map.html           # Leaflet map: composite score dots, side panel, client-side filters
│   └── partials/
│       ├── results_table.html   # HTMX fragment: paginated ranked table
│       └── zip_detail.html      # HTMX fragment: score hero, Market Health, metrics, Redfin data
└── static/
    ├── style.css          # Dark theme with CSS custom properties
    └── app.js             # Sliders, range sliders, filters, HTMX, URL persistence, sorting
```

## Testing

92 tests covering scoring engine, all pipeline modules, API endpoints, and frontend templates.

```bash
pytest tests/ -v              # Full suite
pytest tests/test_scoring.py  # Just scoring
pytest tests/test_app.py      # Just API endpoints
```

Tests use in-memory SQLite with `StaticPool` for connection sharing across FastAPI TestClient requests.

## Development Notes

- **Python 3.12** required (uses `str | None` union syntax). Install via `brew install python@3.12` on macOS.
- **No Alembic** — schema migrations are handled by deleting the DB and re-running the pipeline.
- **Redfin file is 1.5GB** — cached in `data/`. Delete to force re-download.
- **`data/zip_coords.csv` is the one committed file in `data/`** — static ZIP lat/lng coordinates for the map. Don't gitignore it.
- **Git:** Don't use `git add -A` — sibling directories in the parent folder will be picked up. Use specific file paths.
- **API keys** go in `.env` (gitignored). Template at `.env.example`.
