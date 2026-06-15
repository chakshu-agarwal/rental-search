"""Zillow SFR CSV downloader and parser.

Downloads ZORI-SFR (rent index) and ZHVI-SFR (home value index) CSV files,
extracts the latest month's value per ZIP code, computes appreciation from
ZHVI time-series, and upserts into zip_data.
"""

from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pandas as pd
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import ZipData

ZORI_URL = (
    "https://files.zillowstatic.com/research/public_csvs/zori/"
    "Zip_zori_uc_sfrcondomfr_sm_month.csv"
)
ZHVI_URL = (
    "https://files.zillowstatic.com/research/public_csvs/zhvi/"
    "Zip_zhvi_uc_sfr_tier_0.33_0.67_sm_sa_month.csv"
)

META_COLS = {"RegionID", "SizeRank", "RegionName", "RegionType", "StateName", "State", "City", "Metro", "CountyName"}


def download_zillow_csv(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
    return dest


def parse_zillow_csv(filepath: Path) -> dict[str, dict]:
    """Parse a Zillow CSV, extracting latest value per ZIP."""
    df = pd.read_csv(filepath, dtype={"RegionName": str})

    date_cols = [c for c in df.columns if c not in META_COLS]
    date_cols.sort()

    result = {}
    for _, row in df.iterrows():
        zip_code = str(row["RegionName"]).zfill(5)

        value = None
        month = None
        for col in reversed(date_cols):
            if pd.notna(row[col]):
                value = float(row[col])
                month = col
                break

        if value is not None:
            result[zip_code] = {
                "value": value,
                "month": month,
                "state": row.get("State", ""),
                "city": row.get("City", ""),
            }

    return result


def parse_zillow_zhvi_with_history(filepath: Path, lookback_years: list[int] = [5, 10]) -> dict[str, dict]:
    """Parse ZHVI CSV extracting latest value AND historical values for appreciation.

    For each ZIP, finds the latest non-NaN value and the values closest to
    N years prior for each lookback period.
    """
    df = pd.read_csv(filepath, dtype={"RegionName": str})

    date_cols = [c for c in df.columns if c not in META_COLS]
    date_cols.sort()

    # Parse date columns into datetime objects for lookback matching
    date_col_dates = []
    for col in date_cols:
        try:
            date_col_dates.append((col, datetime.strptime(col, "%Y-%m-%d")))
        except ValueError:
            continue

    result = {}
    for _, row in df.iterrows():
        zip_code = str(row["RegionName"]).zfill(5)

        # Find latest non-NaN value
        value = None
        month = None
        latest_date = None
        for col, dt in reversed(date_col_dates):
            if pd.notna(row[col]):
                value = float(row[col])
                month = col
                latest_date = dt
                break

        if value is None:
            continue

        entry = {
            "value": value,
            "month": month,
            "state": row.get("State", ""),
            "city": row.get("City", ""),
        }

        # Find historical values for each lookback period
        for years in lookback_years:
            target_date = latest_date - timedelta(days=years * 365.25)
            key = f"value_{years}yr_ago"

            # Find closest date column within 6 months of target
            best_col = None
            best_gap = timedelta(days=183)  # 6 month max
            for col, dt in date_col_dates:
                gap = abs(dt - target_date)
                if gap < best_gap and pd.notna(row[col]):
                    best_gap = gap
                    best_col = col

            if best_col is not None:
                entry[key] = float(row[best_col])
            else:
                entry[key] = None

        result[zip_code] = entry

    return result


def _compute_appreciation(current: float | None, historical: float | None, years: int) -> float | None:
    """Compute annualized appreciation percentage."""
    if current is None or historical is None or historical <= 0 or years <= 0:
        return None
    return ((current / historical) ** (1.0 / years) - 1) * 100


def load_zillow(session: Session, zori_path: Path, zhvi_path: Path) -> dict:
    """Parse ZORI + ZHVI CSVs and upsert into zip_data.

    ZHVI is parsed with historical values for appreciation computation.
    """
    rents = parse_zillow_csv(zori_path)
    values = parse_zillow_zhvi_with_history(zhvi_path, lookback_years=[5, 10])

    all_zips = set(rents.keys()) | set(values.keys())
    count = 0

    for zip_code in all_zips:
        rent_data = rents.get(zip_code, {})
        value_data = values.get(zip_code, {})

        zillow_rent = rent_data.get("value")
        zillow_home_value = value_data.get("value")

        state = rent_data.get("state") or value_data.get("state") or ""
        city = rent_data.get("city") or value_data.get("city") or ""
        month = rent_data.get("month") or value_data.get("month") or ""

        # Rent-to-price ratio (monthly %)
        rtp = None
        if zillow_rent and zillow_home_value and zillow_home_value > 0:
            rtp = (zillow_rent / zillow_home_value) * 100

        # Historical values and appreciation
        zhvi_5yr_ago = value_data.get("value_5yr_ago")
        zhvi_10yr_ago = value_data.get("value_10yr_ago")
        appreciation_5yr = _compute_appreciation(zillow_home_value, zhvi_5yr_ago, 5)
        appreciation_10yr = _compute_appreciation(zillow_home_value, zhvi_10yr_ago, 10)

        row_data = {
            "zip_code": zip_code,
            "state": state,
            "city": city,
            "zillow_rent": zillow_rent,
            "zillow_home_value": zillow_home_value,
            "rent_to_price_ratio": rtp,
            "rtp_source": "zillow" if rtp is not None else None,
            "zillow_month": month,
            "zhvi_5yr_ago": zhvi_5yr_ago,
            "zhvi_10yr_ago": zhvi_10yr_ago,
            "appreciation_5yr": appreciation_5yr,
            "appreciation_10yr": appreciation_10yr,
        }

        stmt = (
            insert(ZipData)
            .values(**row_data)
            .on_conflict_do_update(
                index_elements=["zip_code"],
                set_={k: v for k, v in row_data.items() if k != "zip_code"},
            )
        )
        session.execute(stmt)
        count += 1

    session.commit()
    return {"records_processed": count}
