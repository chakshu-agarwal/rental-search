"""BLS QCEW bulk CSV fetcher.

Downloads annual single-file CSV from BLS, filters to all-industries (10),
all-ownership (0), county-level (70). Maps county job growth to ZIPs via crosswalk.
"""

import zipfile
from pathlib import Path

import httpx
import pandas as pd
from sqlalchemy.orm import Session

from rental_screener.models import ZipData, ZipCounty

BLS_URL = "https://data.bls.gov/cew/data/files/{year}/csv/{year}_annual_singlefile.zip"


def download_bls(year: int, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    zip_path = dest.parent / f"{year}_annual_singlefile.zip"

    with httpx.Client(timeout=300, follow_redirects=True) as client:
        resp = client.get(BLS_URL.format(year=year))
        resp.raise_for_status()
        zip_path.write_bytes(resp.content)

    with zipfile.ZipFile(zip_path) as zf:
        csv_name = [n for n in zf.namelist() if n.endswith(".csv")][0]
        zf.extract(csv_name, dest.parent)
        extracted = dest.parent / csv_name
        extracted.rename(dest)

    zip_path.unlink()
    return dest


def parse_bls_csv(filepath: Path) -> list[dict]:
    df = pd.read_csv(
        filepath,
        dtype={"area_fips": str, "industry_code": str, "own_code": str, "agglvl_code": str},
        usecols=[
            "area_fips", "own_code", "industry_code", "agglvl_code",
            "annual_avg_emplvl", "oty_annual_avg_emplvl_pct_chg",
        ],
    )

    mask = (
        (df["industry_code"] == "10") &
        (df["own_code"] == "0") &
        (df["agglvl_code"] == "70")
    )
    filtered = df[mask]

    records = []
    for _, row in filtered.iterrows():
        pct = row["oty_annual_avg_emplvl_pct_chg"]
        records.append({
            "county_fips": row["area_fips"],
            "industry_code": row["industry_code"],
            "job_growth_pct": float(pct) if pd.notna(pct) else None,
        })

    return records


def load_bls(session: Session, records: list[dict]) -> dict:
    county_growth = {r["county_fips"]: r["job_growth_pct"] for r in records}

    primary_mappings = (
        session.query(ZipCounty)
        .filter(ZipCounty.is_primary == True)
        .all()
    )

    count = 0
    for mapping in primary_mappings:
        growth = county_growth.get(mapping.county_fips)
        if growth is not None:
            zip_row = session.query(ZipData).filter_by(zip_code=mapping.zip_code).first()
            if zip_row:
                zip_row.job_growth_pct = growth
                count += 1

    session.commit()
    return {"records_processed": count}
