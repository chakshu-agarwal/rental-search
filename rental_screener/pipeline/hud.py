"""HUD Fair Market Rent API fetcher.

Fetches bedroom-level FMR data from the HUD User API using a two-step approach:

1. State endpoint (/fmr/statedata/{state}): returns metro areas + counties
   - For each metro with smallarea_status="1", fetch ZIP-level FMR
   - County-level FMR used for non-small-area areas, mapped to ZIPs via crosswalk

2. Metro endpoint (/fmr/data/{metro_code}): returns ZIP-level basicdata
   - Only called for metros with smallarea_status="1"

Requires bearer token (free, 1-2 day approval from HUD).
Rate limit: 60 requests/minute — we add 1-second delays.
"""

import time

import httpx
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import HudFmr, ZipCounty

HUD_BASE = "https://www.huduser.gov/hudapi/public/fmr"

STATE_CODES = [
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL",
    "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
    "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH",
    "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI",
    "WY",
]


def _safe_float(val) -> float | None:
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _make_fmr_record(entry: dict, fiscal_year: int) -> dict | None:
    """Convert an API entry (ZIP or county-level) to an hud_fmr record dict."""
    zip_code = str(entry.get("zip_code", "")).strip()
    if not zip_code or not zip_code.isdigit():
        return None

    return {
        "zip_code": zip_code,
        "fiscal_year": fiscal_year,
        "br0": _safe_float(entry.get("Efficiency")),
        "br1": _safe_float(entry.get("One-Bedroom")),
        "br2": _safe_float(entry.get("Two-Bedroom")),
        "br3": _safe_float(entry.get("Three-Bedroom")),
        "br4": _safe_float(entry.get("Four-Bedroom")),
        "smallarea_status": entry.get("smallarea_status") == "1" if "smallarea_status" in entry else None,
    }


def fetch_hud_state(token: str, state_code: str) -> dict:
    """Fetch state-level FMR data (metros + counties)."""
    url = f"{HUD_BASE}/statedata/{state_code}"
    with httpx.Client(timeout=30) as client:
        resp = client.get(url, headers={"Authorization": f"Bearer {token}"})
        resp.raise_for_status()
        return resp.json()


def fetch_hud_metro(token: str, metro_code: str) -> dict:
    """Fetch ZIP-level FMR data for a small-area metro."""
    url = f"{HUD_BASE}/data/{metro_code}"
    with httpx.Client(timeout=30) as client:
        resp = client.get(url, headers={"Authorization": f"Bearer {token}"})
        resp.raise_for_status()
        return resp.json()


def parse_state_response(raw: dict) -> tuple[list[dict], list[dict]]:
    """Parse state endpoint response.

    Returns (small_area_metros, county_fmr_records).
    - small_area_metros: list of metro dicts with 'code' to fetch ZIP-level data
    - county_fmr_records: list of county-level FMR dicts with fips_code
    """
    data = raw.get("data", {})
    fiscal_year = data.get("year", 2025)

    # Find metros with small area status for ZIP-level fetch
    metros = data.get("metroareas", [])
    small_area_metros = [
        {"code": m["code"], "name": m.get("metro_name", "")}
        for m in metros
        if m.get("smallarea_status") == "1" and m.get("code")
    ]

    # Parse county-level FMR for fallback
    counties = data.get("counties", [])
    county_records = []
    for c in counties:
        fips = str(c.get("fips_code", "")).strip()
        if not fips:
            continue
        # Store county FIPS (first 5 digits) and FMR values
        county_records.append({
            "county_fips": fips[:5] if len(fips) >= 5 else fips,
            "fiscal_year": fiscal_year,
            "br0": _safe_float(c.get("Efficiency")),
            "br1": _safe_float(c.get("One-Bedroom")),
            "br2": _safe_float(c.get("Two-Bedroom")),
            "br3": _safe_float(c.get("Three-Bedroom")),
            "br4": _safe_float(c.get("Four-Bedroom")),
        })

    return small_area_metros, county_records


def parse_metro_response(raw: dict) -> list[dict]:
    """Parse metro endpoint response into ZIP-level FMR records."""
    data = raw.get("data", {})
    fiscal_year = data.get("year", 2025)
    basic_data = data.get("basicdata", [])

    records = []
    for entry in basic_data:
        rec = _make_fmr_record(entry, fiscal_year)
        if rec:
            records.append(rec)

    return records


def load_hud(session: Session, records: list[dict]) -> dict:
    """Upsert FMR records into hud_fmr table."""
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


def load_county_fmr_via_crosswalk(session: Session, county_records: list[dict]) -> dict:
    """Map county-level FMR to ZIPs using the crosswalk table.

    For ZIPs that don't have direct (small-area) FMR, use the primary county's FMR.
    """
    # Build county → FMR lookup
    county_fmr = {}
    for cr in county_records:
        county_fmr[cr["county_fips"]] = cr

    # Get all primary crosswalk mappings
    primary_mappings = (
        session.query(ZipCounty)
        .filter(ZipCounty.is_primary == True)
        .all()
    )

    count = 0
    for mapping in primary_mappings:
        # Skip ZIPs that already have direct FMR data
        existing = session.query(HudFmr).filter_by(zip_code=mapping.zip_code).first()
        if existing:
            continue

        fmr = county_fmr.get(mapping.county_fips)
        if not fmr:
            continue

        rec = {
            "zip_code": mapping.zip_code,
            "fiscal_year": fmr["fiscal_year"],
            "br0": fmr["br0"],
            "br1": fmr["br1"],
            "br2": fmr["br2"],
            "br3": fmr["br3"],
            "br4": fmr["br4"],
            "smallarea_status": False,
        }
        stmt = (
            insert(HudFmr)
            .values(**rec)
            .on_conflict_do_update(
                index_elements=["zip_code", "fiscal_year"],
                set_={k: v for k, v in rec.items() if k not in ("zip_code", "fiscal_year")},
            )
        )
        session.execute(stmt)
        count += 1

    session.commit()
    return {"records_processed": count}
