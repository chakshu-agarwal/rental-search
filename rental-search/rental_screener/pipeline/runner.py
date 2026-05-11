"""Pipeline orchestrator — runs data source modules in order.

Execution order:
1. crosswalk (ZIP-to-county mapping, needed before BLS)
2. zillow (rent + home values, creates zip_data rows)
3. census (demographics, merges into zip_data)
4. bls (job growth, needs crosswalk + zip_data)
5. hud (FMR, optional)
6. insurance (state lookup, needs zip_data)
7. regulations (state exclusion seed)
8. merge (derived ratios, needs all raw data)
"""

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from rental_screener.models import PipelineRun
from rental_screener.pipeline.crosswalk import download_crosswalk, load_crosswalk
from rental_screener.pipeline.zillow import download_zillow_csv, load_zillow, ZORI_URL, ZHVI_URL
from rental_screener.pipeline.census import fetch_census_state, parse_census_response, load_census, STATE_FIPS
from rental_screener.pipeline.bls import download_bls, parse_bls_csv, load_bls
from rental_screener.pipeline.hud import (
    fetch_hud_state, fetch_hud_metro, parse_state_response, parse_metro_response,
    load_hud, load_county_fmr_via_crosswalk, STATE_CODES,
)
from rental_screener.pipeline.insurance import load_insurance
from rental_screener.pipeline.regulations import load_regulations
from rental_screener.pipeline.redfin import download_redfin, parse_redfin, load_redfin
from rental_screener.pipeline.merge import compute_derived_ratios

SOURCES = [
    {"name": "crosswalk", "run": "_run_crosswalk"},
    {"name": "redfin", "run": "_run_redfin"},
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
    bls_year: int = 2024,
    census_year: int = 2023,
) -> None:
    skip = skip or set()
    data_dir.mkdir(parents=True, exist_ok=True)

    for source in SOURCES:
        name = source["name"]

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


def _run_redfin(session: Session, data_dir: Path, **kwargs) -> dict:
    filepath = data_dir / "redfin_market_tracker.tsv"
    if not filepath.exists():
        download_redfin(filepath)
    all_residential, property_types = parse_redfin(filepath)
    return load_redfin(session, all_residential, property_types)


def _run_zillow(session: Session, data_dir: Path, **kwargs) -> dict:
    zori_path = data_dir / "zillow_zori_sfr.csv"
    zhvi_path = data_dir / "zillow_zhvi_sfr.csv"
    if not zori_path.exists():
        download_zillow_csv(ZORI_URL, zori_path)
    if not zhvi_path.exists():
        download_zillow_csv(ZHVI_URL, zhvi_path)
    return load_zillow(session, zori_path, zhvi_path)


def _run_census(session: Session, census_key: str | None = None, census_year: int = 2024, **kwargs) -> dict:
    if not census_key:
        raise ValueError("Census API key required. Set CENSUS_API_KEY in .env")

    from rental_screener.pipeline.census import fetch_census_all, load_census_prev

    # Step 1: Fetch previous year and store population as population_prev
    prev_year = census_year - 1
    print(f"[census] Fetching {prev_year} vintage for population_prev...")
    raw_prev = fetch_census_all(census_key, year=prev_year)
    records_prev = parse_census_response(raw_prev, vintage=str(prev_year))
    load_census_prev(session, records_prev)

    # Step 2: Fetch current year as the primary data
    print(f"[census] Fetching {census_year} vintage as primary...")
    raw = fetch_census_all(census_key, year=census_year)
    records = parse_census_response(raw, vintage=str(census_year))
    stats = load_census(session, records)

    return {"records_processed": stats["records_processed"]}


def _run_bls(session: Session, data_dir: Path, bls_year: int = 2023, **kwargs) -> dict:
    filepath = data_dir / f"bls_qcew_{bls_year}.csv"
    if not filepath.exists():
        download_bls(bls_year, filepath)
    records = parse_bls_csv(filepath)
    return load_bls(session, records)


def _run_hud(session: Session, hud_token: str | None = None, **kwargs) -> dict:
    if not hud_token:
        raise ValueError("HUD API token required. Set HUD_API_TOKEN in .env")

    import time
    total_zip = 0
    total_county = 0
    all_county_records = []

    for state in STATE_CODES:
        try:
            print(f"[hud] Fetching state {state}...")
            raw = fetch_hud_state(hud_token, state)
            small_area_metros, county_records = parse_state_response(raw)
            all_county_records.extend(county_records)
            time.sleep(1)  # Rate limiting

            # Fetch ZIP-level FMR for small-area metros
            for metro in small_area_metros:
                try:
                    metro_raw = fetch_hud_metro(hud_token, metro["code"])
                    zip_records = parse_metro_response(metro_raw)
                    if zip_records:
                        stats = load_hud(session, zip_records)
                        total_zip += stats["records_processed"]
                    time.sleep(1)  # Rate limiting
                except Exception as e:
                    print(f"[hud] Metro {metro['code']} ({metro['name']}) failed: {e}")

        except Exception as e:
            print(f"[hud] State {state} failed: {e}")

    # Map county-level FMR to ZIPs via crosswalk (for ZIPs without direct FMR)
    print(f"[hud] Mapping {len(all_county_records)} county FMR records to ZIPs...")
    county_stats = load_county_fmr_via_crosswalk(session, all_county_records)
    total_county = county_stats["records_processed"]

    print(f"[hud] Done: {total_zip} ZIP-level + {total_county} county-mapped = {total_zip + total_county} total")
    return {"records_processed": total_zip + total_county}


def _run_insurance(session: Session, **kwargs) -> dict:
    return load_insurance(session)


def _run_regulations(session: Session, **kwargs) -> dict:
    return load_regulations(session)


def _run_merge(session: Session, **kwargs) -> dict:
    return compute_derived_ratios(session)
