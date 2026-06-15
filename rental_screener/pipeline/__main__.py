"""CLI entry point for the rental screener data pipeline.

Usage:
    python -m rental_screener.pipeline [OPTIONS]
"""

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from rental_screener.db import init_db
from rental_screener.pipeline.runner import run_pipeline

VALID_SOURCES = {"crosswalk", "redfin", "zillow", "census", "bls", "hud", "insurance", "regulations", "merge"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Rental screener data pipeline — fetch, normalize, and merge data into SQLite.",
    )
    parser.add_argument(
        "--output", default="rental_screener.db",
        help="SQLite database file path (default: rental_screener.db)",
    )
    parser.add_argument(
        "--data-dir", default="data",
        help="Directory for downloaded raw files (default: data)",
    )
    parser.add_argument(
        "--skip", nargs="*", default=[],
        choices=sorted(VALID_SOURCES),
        help="Sources to skip (e.g., --skip bls hud)",
    )
    parser.add_argument(
        "--only", default=None,
        choices=sorted(VALID_SOURCES),
        help="Run only this source",
    )
    parser.add_argument("--census-key", default=None, help="Census ACS API key")
    parser.add_argument("--hud-token", default=None, help="HUD FMR API bearer token")
    parser.add_argument("--bls-year", type=int, default=2024, help="BLS QCEW data year (default: 2024)")
    parser.add_argument("--census-year", type=int, default=2024, help="Census ACS vintage year (default: 2024). Previous year fetched automatically for population growth.")
    return parser


def main():
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args()

    census_key = args.census_key or os.getenv("CENSUS_API_KEY")
    hud_token = args.hud_token or os.getenv("HUD_API_TOKEN")

    engine = init_db(args.output)

    skip = set(args.skip)
    only = {args.only} if args.only else None

    print(f"[pipeline] Database: {args.output}")
    print(f"[pipeline] Data dir: {args.data_dir}")
    if skip:
        print(f"[pipeline] Skipping: {', '.join(sorted(skip))}")
    if only:
        print(f"[pipeline] Only running: {', '.join(sorted(only))}")

    with Session(engine) as session:
        run_pipeline(
            session=session,
            data_dir=Path(args.data_dir),
            skip=skip,
            only=only,
            census_key=census_key,
            hud_token=hud_token,
            bls_year=args.bls_year,
            census_year=args.census_year,
        )

    print("[pipeline] Done.")


if __name__ == "__main__":
    main()
