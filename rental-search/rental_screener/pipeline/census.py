"""Census ACS demographic data fetcher.

Queries the Census ACS 5-year estimates API for ZCTAs, one state at a time.

Note on population_prev: fetches a single ACS vintage per run. population_growth_pct
requires running the pipeline for two consecutive vintage years.
"""

import httpx
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import ZipData

ACS_BASE = "https://api.census.gov/data/{year}/acs/acs5"

VARIABLES = {
    "B01003_001E": "population",
    "B19013_001E": "median_income",
    "B25064_001E": "median_rent",
    "B25077_001E": "median_home_value",
    "B25002_001E": "total_housing_units",
    "B25002_003E": "vacant_units",
    "B25004_002E": "vacant_for_rent",
    "B25003_002E": "owner_occupied",
    "B25003_003E": "renter_occupied",
    "B25024_001E": "total_structures",
    "B25024_003E": "units_3_to_4",
    "B25024_002E": "units_2",
}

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

STATE_FIPS = list(FIPS_TO_STATE.keys())


def fetch_census_state(api_key: str, state_fips: str, year: int = 2023) -> list[list[str]]:
    """Fetch ACS data for ZCTAs. state_fips is ignored — queries all ZCTAs nationally."""
    return fetch_census_all(api_key, year)


def fetch_census_all(api_key: str, year: int = 2023) -> list[list[str]]:
    """Fetch ACS data for ALL ZCTAs nationally in a single request."""
    var_list = ",".join(VARIABLES.keys())
    url = ACS_BASE.format(year=year)
    params = {
        "get": f"NAME,{var_list}",
        "for": "zip code tabulation area:*",
        "key": api_key,
    }
    with httpx.Client(timeout=120) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()


def _safe_int(val) -> int | None:
    try:
        v = int(val)
        return v if v >= 0 else None
    except (ValueError, TypeError):
        return None


def _safe_float(val) -> float | None:
    try:
        v = float(val)
        return v if v >= 0 else None
    except (ValueError, TypeError):
        return None


def parse_census_response(raw: list[list[str]], vintage: str) -> list[dict]:
    header = raw[0]
    zip_col = header.index("zip code tabulation area")
    state_col = header.index("state") if "state" in header else None

    col_map = {}
    for var_code, field_name in VARIABLES.items():
        if var_code in header:
            col_map[field_name] = header.index(var_code)

    records = []
    for row in raw[1:]:
        zip_code = str(row[zip_col]).zfill(5)

        state = ""
        if state_col is not None:
            state_fips = str(row[state_col]).zfill(2)
            state = FIPS_TO_STATE.get(state_fips, "")

        rec = {"zip_code": zip_code, "state": state, "census_vintage": vintage}

        int_fields = [
            "population", "total_housing_units", "vacant_units",
            "vacant_for_rent", "owner_occupied", "renter_occupied",
            "total_structures", "units_2", "units_3_to_4",
        ]
        for field in int_fields:
            if field in col_map:
                rec[field] = _safe_int(row[col_map[field]])

        float_fields = ["median_income", "median_rent", "median_home_value"]
        for field in float_fields:
            if field in col_map:
                rec[field] = _safe_float(row[col_map[field]])

        u2 = rec.pop("units_2", None) or 0
        u34 = rec.pop("units_3_to_4", None) or 0
        rec["units_2_to_4"] = u2 + u34 if (u2 or u34) else None

        total = rec.get("total_housing_units")
        vacant = rec.get("vacant_units")
        if total and total > 0 and vacant is not None:
            rec["vacancy_rate"] = (vacant / total) * 100

        total_struct = rec.get("total_structures")
        u24 = rec.get("units_2_to_4")
        if total_struct and total_struct > 0 and u24 is not None:
            rec["small_mf_pct"] = (u24 / total_struct) * 100

        records.append(rec)

    return records


def load_census(session: Session, records: list[dict]) -> dict:
    census_fields = {
        "population", "median_income", "median_rent", "median_home_value",
        "total_housing_units", "vacant_units", "vacant_for_rent", "owner_occupied", "renter_occupied",
        "units_2_to_4", "total_structures", "vacancy_rate", "small_mf_pct",
        "census_vintage", "state",
    }

    for rec in records:
        insert_data = {k: v for k, v in rec.items() if k in census_fields or k == "zip_code"}
        if "state" not in insert_data:
            insert_data["state"] = ""

        update_data = {k: v for k, v in insert_data.items() if k not in ("zip_code", "state")}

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


def load_census_prev(session: Session, records: list[dict]) -> dict:
    """Load only population from a previous Census vintage into population_prev.

    Used to compute population_growth_pct during the merge step.
    """
    count = 0
    for rec in records:
        pop = rec.get("population")
        if pop is None:
            continue
        zip_code = rec["zip_code"]
        row = session.query(ZipData).filter_by(zip_code=zip_code).first()
        if row:
            row.population_prev = pop
            count += 1

    session.commit()
    return {"records_processed": count}
