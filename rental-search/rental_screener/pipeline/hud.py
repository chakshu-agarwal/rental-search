"""HUD Fair Market Rent API fetcher.

Fetches bedroom-level FMR data per state from the HUD User API.
Requires bearer token (free, 1-2 day approval).
"""

import httpx
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import HudFmr

HUD_BASE = "https://www.huduser.gov/hudapi/public/fmr"

STATE_CODES = [
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL",
    "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
    "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH",
    "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI",
    "WY",
]


def fetch_hud_state(token: str, state_code: str) -> dict:
    url = f"{HUD_BASE}/statedata/{state_code}"
    with httpx.Client(timeout=30) as client:
        resp = client.get(url, headers={"Authorization": f"Bearer {token}"})
        resp.raise_for_status()
        return resp.json()


def parse_hud_response(raw: dict) -> list[dict]:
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
