"""State regulation seed data.

Pre-excluded states with rent control or hostile eviction frameworks.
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
