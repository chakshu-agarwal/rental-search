"""State-level average annual homeowner insurance premiums.

Source: NAIC and III state-level data. Rough averages for screening-level cost modeling.
Updated: 2024 estimates.
"""

from sqlalchemy.orm import Session

from rental_screener.models import ZipData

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
