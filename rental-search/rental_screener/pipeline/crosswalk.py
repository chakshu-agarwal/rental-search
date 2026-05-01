"""ZIP-to-county crosswalk from Census ZCTA-to-county relationship file.

Source: https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt
Format: Pipe-delimited text with header row.
"""

from pathlib import Path

import httpx
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert

from rental_screener.models import ZipCounty

CROSSWALK_URL = (
    "https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/"
    "tab20_zcta520_county20_natl.txt"
)


def download_crosswalk(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=60) as client:
        resp = client.get(CROSSWALK_URL)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
    return dest


def parse_crosswalk(filepath: Path) -> list[dict]:
    records: dict[str, list[dict]] = {}

    with open(filepath) as f:
        header = f.readline().strip().split("|")
        zip_idx = header.index("GEOID_ZCTA5_20")
        county_idx = header.index("GEOID_COUNTY_20")
        area_idx = header.index("AREALAND_PART")

        for line in f:
            parts = line.strip().split("|")
            if len(parts) <= max(zip_idx, county_idx, area_idx):
                continue
            zip_code = parts[zip_idx]
            county_fips = parts[county_idx]
            area = int(parts[area_idx])

            records.setdefault(zip_code, []).append({
                "zip_code": zip_code,
                "county_fips": county_fips,
                "area": area,
                "is_primary": False,
            })

    flat = []
    for zip_code, mappings in records.items():
        mappings.sort(key=lambda x: x["area"], reverse=True)
        mappings[0]["is_primary"] = True
        for m in mappings:
            flat.append({
                "zip_code": m["zip_code"],
                "county_fips": m["county_fips"],
                "is_primary": m["is_primary"],
            })

    return flat


def load_crosswalk(session: Session, filepath: Path) -> dict:
    records = parse_crosswalk(filepath)

    for record in records:
        stmt = (
            insert(ZipCounty)
            .values(**record)
            .on_conflict_do_update(
                index_elements=["zip_code", "county_fips"],
                set_={"is_primary": record["is_primary"]},
            )
        )
        session.execute(stmt)

    session.commit()
    return {"records_processed": len(records)}
