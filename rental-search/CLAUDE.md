# Rental Property Investment Screener

## Quick Start

```bash
# Set up
cd rental-search
/opt/homebrew/bin/python3.12 -m venv .venv312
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
- **Web app** (`app.py`): serves homepage, screener, map, and JSON API
- **Templates**: HTMX partials for live re-scoring without page reload

## Key Design Decisions

- **Band scoring for all variables** — single `band_score()` function. "Higher is better" variables use wide ideal ranges.
- **Price priority: Redfin > Zillow > Census** — Redfin uses actual MLS sales, Zillow ZHVI is modeled estimates.
- **Rental vacancy (not total vacancy)** in scoring — Census B25004_002E specifically tracks units vacant for rent.
- **Market Health narrative** — explains composite score in plain language, adds Redfin real-time context. Not a separate scoring system.
- **Minimum market size filter** — Redfin sold >= 5 AND renters >= 200 AND population >= 5000.
- **Continental US only** — AK, HI, territories filtered out.

## Data Sources

| Source | Auth | Size | Update Freq |
|--------|------|------|-------------|
| Redfin market tracker | None | 1.5GB TSV | Weekly |
| Zillow ZORI + ZHVI | None | ~10MB CSV each | Monthly |
| Census ACS | Free API key | API calls | Annually |
| BLS QCEW | None | ~70MB ZIP | Annually |
| HUD FMR | Free bearer token | API calls | Annually |

## DB Schema

SQLite at `rental_screener.db`. Delete and re-run pipeline for schema changes (`create_all()` doesn't add columns).

Key tables: `zip_data` (main), `redfin_property_types`, `hud_fmr`, `zip_county`, `state_regulation`, `pipeline_runs`.

## Pipeline Flags

```bash
python -m rental_screener.pipeline --help
python -m rental_screener.pipeline --skip redfin hud  # Skip slow sources
python -m rental_screener.pipeline --only zillow       # Single source refresh
python -m rental_screener.pipeline --bls-year 2024     # Specify BLS year
```

## Testing

92 tests covering scoring, pipeline modules, API endpoints, and frontend templates.
Tests use in-memory SQLite with `StaticPool` for connection sharing.
