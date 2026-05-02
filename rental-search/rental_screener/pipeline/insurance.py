"""State-level average annual homeowner insurance premiums and property tax rates.

Source: NAIC/III for insurance, Tax Foundation for property tax rates.
These are rough state averages for screening-level cost modeling.
"""

from sqlalchemy.orm import Session

from rental_screener.models import ZipData

# Annual homeowner insurance premium by state (dollars)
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

# Effective property tax rate by state (as decimal, e.g., 0.022 = 2.2%)
# Source: Tax Foundation, 2024 estimates of effective rates on owner-occupied housing
STATE_PROPERTY_TAX_RATE: dict[str, float] = {
    "AL": 0.0039, "AK": 0.0120, "AZ": 0.0060, "AR": 0.0061,
    "CA": 0.0071, "CO": 0.0051, "CT": 0.0198, "DE": 0.0055,
    "DC": 0.0056, "FL": 0.0082, "GA": 0.0083, "HI": 0.0028,
    "ID": 0.0063, "IL": 0.0210, "IN": 0.0082, "IA": 0.0152,
    "KS": 0.0141, "KY": 0.0083, "LA": 0.0053, "ME": 0.0129,
    "MD": 0.0099, "MA": 0.0112, "MI": 0.0144, "MN": 0.0107,
    "MS": 0.0065, "MO": 0.0091, "MT": 0.0074, "NE": 0.0160,
    "NV": 0.0053, "NH": 0.0186, "NJ": 0.0223, "NM": 0.0073,
    "NY": 0.0146, "NC": 0.0077, "ND": 0.0098, "OH": 0.0153,
    "OK": 0.0087, "OR": 0.0087, "PA": 0.0146, "RI": 0.0139,
    "SC": 0.0056, "SD": 0.0124, "TN": 0.0064, "TX": 0.0168,
    "UT": 0.0058, "VT": 0.0182, "VA": 0.0080, "WA": 0.0088,
    "WV": 0.0058, "WI": 0.0164, "WY": 0.0057,
}


def load_insurance(session: Session) -> dict:
    """Set insurance_annual and property_tax_rate on all ZipData rows based on state lookup.
    Returns dict with 'records_processed' count.
    """
    zips = session.query(ZipData).all()
    count = 0
    for z in zips:
        changed = False
        premium = STATE_INSURANCE.get(z.state)
        if premium is not None:
            z.insurance_annual = premium
            changed = True
        tax_rate = STATE_PROPERTY_TAX_RATE.get(z.state)
        if tax_rate is not None:
            z.property_tax_rate = tax_rate
            changed = True
        if changed:
            count += 1
    session.commit()
    return {"records_processed": count}
