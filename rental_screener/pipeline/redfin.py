"""Redfin market tracker data fetcher.

Downloads the ZIP-level market tracker TSV from Redfin's public S3 bucket,
parses it to extract latest-period data for multiple property types,
computes Redfin-based appreciation from historical data, and stores results.

Source: https://redfin-public-data.s3.us-west-2.amazonaws.com/redfin_market_tracker/zip_code_market_tracker.tsv000.gz
Size: ~1.5GB compressed, ~6.6M rows, 58 columns
Updated: Weekly (Wednesdays)
"""

import gzip
import re
from pathlib import Path

import httpx
import pandas as pd
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import ZipData, RedfenPropertyType

REDFIN_URL = (
    "https://redfin-public-data.s3.us-west-2.amazonaws.com/"
    "redfin_market_tracker/zip_code_market_tracker.tsv000.gz"
)

# Map Redfin property type names to our short codes
PROPERTY_TYPE_MAP = {
    "All Residential": "All_Residential",
    "Single Family Residential": "SFR",
    "Multi-Family (2-4 Unit)": "MF_2_4",
    "Townhouse": "Townhouse",
    "Condo/Co-op": "Condo",
}


def download_redfin(dest: Path) -> Path:
    """Download and decompress the Redfin market tracker gzip file.

    Streams the download to avoid loading 1.5GB into memory.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    gz_path = dest.parent / "redfin_market_tracker.tsv.gz"

    print("[redfin] Downloading Redfin market tracker (~1.5GB)...")
    with httpx.Client(timeout=600, follow_redirects=True) as client:
        with client.stream("GET", REDFIN_URL) as resp:
            resp.raise_for_status()
            with open(gz_path, "wb") as f:
                for chunk in resp.iter_bytes(chunk_size=8192):
                    f.write(chunk)

    print("[redfin] Decompressing...")
    with gzip.open(gz_path, "rb") as gz_in:
        with open(dest, "wb") as f_out:
            while True:
                chunk = gz_in.read(8192 * 1024)  # 8MB chunks
                if not chunk:
                    break
                f_out.write(chunk)

    gz_path.unlink()  # Clean up compressed file
    return dest


def _extract_zip(region: str) -> str | None:
    """Extract 5-digit ZIP from Redfin REGION field like 'Zip Code: 47725'."""
    match = re.search(r"(\d{5})", str(region))
    return match.group(1) if match else None


def _compute_appreciation(current: float | None, historical: float | None, years: int) -> float | None:
    """Compute annualized appreciation percentage."""
    if current is None or historical is None or historical <= 0 or years <= 0:
        return None
    return ((current / historical) ** (1.0 / years) - 1) * 100


def parse_redfin(filepath: Path) -> tuple[dict[str, dict], dict[str, list[dict]]]:
    """Parse Redfin TSV into two structures:

    Returns:
        all_residential: {zip_code: {sale_price, list_price, dom, inventory, ...}} — latest All Residential
        property_types: {zip_code: [{type, sale_price, ...}, ...]} — latest per property type
    """
    print("[redfin] Reading TSV (this may take a moment)...")
    df = pd.read_csv(
        filepath,
        sep="\t",
        dtype={"REGION": str},
        usecols=[
            "PERIOD_END", "REGION", "PROPERTY_TYPE", "IS_SEASONALLY_ADJUSTED",
            "MEDIAN_SALE_PRICE", "MEDIAN_LIST_PRICE", "MEDIAN_DOM",
            "INVENTORY", "INVENTORY_YOY", "MONTHS_OF_SUPPLY", "AVG_SALE_TO_LIST",
            "HOMES_SOLD", "NEW_LISTINGS_YOY", "STATE_CODE",
        ],
    )

    # Filter: not seasonally adjusted, property types we care about
    df = df[df["IS_SEASONALLY_ADJUSTED"].astype(str).str.lower() == "false"]
    df = df[df["PROPERTY_TYPE"].isin(PROPERTY_TYPE_MAP.keys())]

    # Extract ZIP code
    df["zip_code"] = df["REGION"].apply(_extract_zip)
    df = df.dropna(subset=["zip_code"])

    # Sort by period end date and keep latest per ZIP+type
    df["PERIOD_END"] = pd.to_datetime(df["PERIOD_END"], errors="coerce")
    df = df.sort_values("PERIOD_END")

    # Get latest period per ZIP per property type
    latest = df.groupby(["zip_code", "PROPERTY_TYPE"]).last().reset_index()

    # Also compute appreciation from historical data
    # Find data from ~5 and ~10 years ago for each ZIP+type
    now = df["PERIOD_END"].max()
    target_5yr = now - pd.Timedelta(days=5 * 365.25)
    target_10yr = now - pd.Timedelta(days=10 * 365.25)

    # Get historical prices (closest to 5yr and 10yr ago)
    historical_prices = {}
    for (zip_code, ptype), group in df.groupby(["zip_code", "PROPERTY_TYPE"]):
        group = group.dropna(subset=["MEDIAN_SALE_PRICE"])
        if group.empty:
            continue

        key = (zip_code, ptype)
        historical_prices[key] = {}

        for label, target_date in [("5yr", target_5yr), ("10yr", target_10yr)]:
            diffs = (group["PERIOD_END"] - target_date).abs()
            closest_idx = diffs.idxmin()
            closest_row = group.loc[closest_idx]
            gap = abs((closest_row["PERIOD_END"] - target_date).days)
            if gap <= 180:  # Within 6 months
                historical_prices[key][label] = closest_row["MEDIAN_SALE_PRICE"]

    print(f"[redfin] Parsed {len(latest)} ZIP-type combinations")

    # Build All Residential dict
    all_residential = {}
    ar_df = latest[latest["PROPERTY_TYPE"] == "All Residential"]
    for _, row in ar_df.iterrows():
        zip_code = row["zip_code"]
        sale_price = row["MEDIAN_SALE_PRICE"] if pd.notna(row["MEDIAN_SALE_PRICE"]) else None
        all_residential[zip_code] = {
            "redfin_sale_price": sale_price,
            "redfin_list_price": row["MEDIAN_LIST_PRICE"] if pd.notna(row["MEDIAN_LIST_PRICE"]) else None,
            "redfin_dom": int(row["MEDIAN_DOM"]) if pd.notna(row["MEDIAN_DOM"]) else None,
            "redfin_inventory": int(row["INVENTORY"]) if pd.notna(row["INVENTORY"]) else None,
            "redfin_months_supply": float(row["MONTHS_OF_SUPPLY"]) if pd.notna(row["MONTHS_OF_SUPPLY"]) else None,
            "redfin_sale_to_list": float(row["AVG_SALE_TO_LIST"]) if pd.notna(row["AVG_SALE_TO_LIST"]) else None,
            "redfin_homes_sold": int(row["HOMES_SOLD"]) if pd.notna(row["HOMES_SOLD"]) else None,
            "redfin_period": str(row["PERIOD_END"].date()) if pd.notna(row["PERIOD_END"]) else None,
            "redfin_new_listings_yoy": float(row["NEW_LISTINGS_YOY"]) if pd.notna(row.get("NEW_LISTINGS_YOY")) else None,
            "redfin_inventory_yoy": float(row["INVENTORY_YOY"]) if pd.notna(row.get("INVENTORY_YOY")) else None,
        }

    # Build property types dict
    property_types: dict[str, list[dict]] = {}
    for _, row in latest.iterrows():
        zip_code = row["zip_code"]
        ptype = PROPERTY_TYPE_MAP.get(row["PROPERTY_TYPE"], row["PROPERTY_TYPE"])
        sale_price = row["MEDIAN_SALE_PRICE"] if pd.notna(row["MEDIAN_SALE_PRICE"]) else None

        # Compute appreciation from historical
        key = (zip_code, row["PROPERTY_TYPE"])
        hist = historical_prices.get(key, {})
        appr_5yr = _compute_appreciation(sale_price, hist.get("5yr"), 5)
        appr_10yr = _compute_appreciation(sale_price, hist.get("10yr"), 10)

        entry = {
            "property_type": ptype,
            "median_sale_price": sale_price,
            "median_list_price": row["MEDIAN_LIST_PRICE"] if pd.notna(row["MEDIAN_LIST_PRICE"]) else None,
            "median_dom": int(row["MEDIAN_DOM"]) if pd.notna(row["MEDIAN_DOM"]) else None,
            "homes_sold": int(row["HOMES_SOLD"]) if pd.notna(row["HOMES_SOLD"]) else None,
            "appreciation_5yr": round(appr_5yr, 2) if appr_5yr is not None else None,
            "appreciation_10yr": round(appr_10yr, 2) if appr_10yr is not None else None,
            "period_end": str(row["PERIOD_END"].date()) if pd.notna(row["PERIOD_END"]) else None,
        }
        property_types.setdefault(zip_code, []).append(entry)

    return all_residential, property_types


def load_redfin(session: Session, all_residential: dict, property_types: dict) -> dict:
    """Store Redfin data: All Residential on ZipData, per-type in redfin_property_types."""

    # Update ZipData with All Residential fields
    ar_count = 0
    for zip_code, data in all_residential.items():
        row = session.query(ZipData).filter_by(zip_code=zip_code).first()
        if row:
            for field, value in data.items():
                setattr(row, field, value)
            ar_count += 1
        else:
            # Create new ZipData row if doesn't exist
            stmt = insert(ZipData).values(zip_code=zip_code, state="", **data).on_conflict_do_update(
                index_elements=["zip_code"],
                set_=data,
            )
            session.execute(stmt)
            ar_count += 1

    # Store property type breakdowns
    pt_count = 0
    for zip_code, types in property_types.items():
        for entry in types:
            rec = {"zip_code": zip_code, **entry}
            stmt = (
                insert(RedfenPropertyType)
                .values(**rec)
                .on_conflict_do_update(
                    index_elements=["zip_code", "property_type"],
                    set_={k: v for k, v in rec.items() if k not in ("zip_code", "property_type")},
                )
            )
            session.execute(stmt)
            pt_count += 1

    session.commit()
    print(f"[redfin] Stored {ar_count} All Residential + {pt_count} property type records")
    return {"records_processed": ar_count + pt_count}
