"""FastAPI application — scoring API + web frontend.

Endpoints:
    GET /                — Main page (Jinja2 template)
    GET /api/scores      — Ranked ZIPs (JSON or HTMX partial)
    GET /api/zip/{code}  — ZIP detail (JSON or HTMX partial)
"""

from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

from rental_screener.db import get_engine
from rental_screener.models import ZipData, HudFmr, StateRegulation, PipelineRun
from rental_screener.config import SCORING_VARIABLES, NON_CONTINENTAL_STATES
from rental_screener.scoring import score_zip

app = FastAPI(title="Rental Screener", version="0.1.0")

BASE_DIR = Path(__file__).parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


def get_db():
    """Dependency: yields a DB session per request."""
    engine = get_engine()
    with Session(engine) as session:
        yield session


def _parse_ranges(params: dict) -> dict[str, dict]:
    """Extract ideal range overrides from query params (r_<key>_min=X, r_<key>_max=Y)."""
    ranges = {}
    for var in SCORING_VARIABLES:
        key = var["key"]
        min_param = f"r_{key}_min"
        max_param = f"r_{key}_max"
        if min_param in params or max_param in params:
            ranges[key] = {
                "ideal_min": float(params[min_param]) if min_param in params else var["ideal_min"],
                "ideal_max": float(params[max_param]) if max_param in params else var["ideal_max"],
                "score_min": var["score_min"],
                "score_max": var["score_max"],
            }
    return ranges


def _parse_weights(params: dict) -> dict[str, int]:
    """Extract weight overrides from query params (w_<key>=<int>)."""
    weights = {}
    for var in SCORING_VARIABLES:
        key = var["key"]
        param_name = f"w_{key}"
        if param_name in params:
            weights[key] = int(params[param_name])
        else:
            weights[key] = var["default_weight"]
    return weights


def _get_excluded_states(session: Session) -> set[str]:
    """Get all states to exclude: regulatory exclusions + non-continental."""
    rows = session.query(StateRegulation).filter(StateRegulation.is_excluded == True).all()
    return {r.state_code for r in rows} | NON_CONTINENTAL_STATES


def _build_fmr_lookup(session: Session) -> dict[str, HudFmr]:
    fmr_lookup: dict[str, HudFmr] = {}
    all_fmrs = session.query(HudFmr).order_by(HudFmr.fiscal_year.desc()).all()
    for fmr in all_fmrs:
        if fmr.zip_code not in fmr_lookup:
            fmr_lookup[fmr.zip_code] = fmr
    return fmr_lookup


def _zip_to_data_dict(z: ZipData, fmr: HudFmr | None = None) -> dict:
    section_8 = None
    if fmr and fmr.br3 and z.zillow_rent and z.zillow_rent > 0:
        section_8 = fmr.br3 / z.zillow_rent

    return {
        "rent_to_price_ratio": z.rent_to_price_ratio,
        "job_growth_pct": z.job_growth_pct,
        "vacancy_rate": z.vacancy_rate,
        "appreciation_10yr": z.appreciation_10yr,
        "operating_cost_pct": z.operating_cost_pct,
        "rent_to_income_pct": z.rent_to_income_pct,
        "population_growth_pct": z.population_growth_pct,
        "small_mf_pct": z.small_mf_pct,
        "section_8_viability": section_8,
    }


def _completeness_count(data_completeness: str) -> int:
    """Extract numerator from '5/6' format."""
    try:
        return int(data_completeness.split("/")[0])
    except (ValueError, IndexError):
        return 0


def _build_result(z: ZipData, score_result: dict) -> dict:
    return {
        "zip_code": z.zip_code,
        "city": z.city,
        "state": z.state,
        "composite_score": score_result["composite_score"],
        "scores": score_result["scores"],
        "data_completeness": score_result["data_completeness"],
        "price": z.redfin_sale_price or z.zillow_home_value or z.median_home_value,
        "price_source": z.price_source,
        "rent": z.zillow_rent or z.median_rent,
        "vacancy_rate": z.vacancy_rate,
        "job_growth_pct": z.job_growth_pct,
        "operating_cost_pct": z.operating_cost_pct,
        "rent_to_price_ratio": z.rent_to_price_ratio,
        "rtp_source": z.rtp_source,
        "appreciation_10yr": z.appreciation_10yr,
        "appreciation_5yr": z.appreciation_5yr,
    }


def _get_pipeline_freshness(session: Session) -> list:
    """Get latest completed pipeline run per source for data freshness footer."""
    subq = (
        session.query(
            PipelineRun.source,
            func.max(PipelineRun.completed_at).label("latest"),
        )
        .filter(PipelineRun.status == "completed")
        .group_by(PipelineRun.source)
        .subquery()
    )
    return (
        session.query(PipelineRun)
        .join(
            subq,
            (PipelineRun.source == subq.c.source)
            & (PipelineRun.completed_at == subq.c.latest),
        )
        .all()
    )


# --- Routes ---


@app.get("/", response_class=HTMLResponse)
def homepage(request: Request, session: Session = Depends(get_db)):
    """Render the landing page with scoring methodology and live stats."""
    excluded = _get_excluded_states(session)
    total_count = session.query(ZipData).filter(~ZipData.state.in_(excluded)).count()
    state_count = (
        session.query(ZipData.state)
        .filter(~ZipData.state.in_(excluded))
        .filter(ZipData.state != "")
        .distinct()
        .count()
    )
    pipeline_runs = _get_pipeline_freshness(session)
    # Only show scored variables (weight > 0) on homepage
    scored_variables = [v for v in SCORING_VARIABLES if v["default_weight"] > 0]

    return templates.TemplateResponse(
        request,
        "home.html",
        {
            "count": total_count,
            "state_count": state_count,
            "variables": scored_variables,
            "excluded_states": excluded,
            "pipeline_runs": pipeline_runs,
        },
    )


@app.get("/screener", response_class=HTMLResponse)
def screener(request: Request, session: Session = Depends(get_db)):
    """Render the screener page with initial scored data (page 1, min completeness 4)."""
    weights = {v["key"]: v["default_weight"] for v in SCORING_VARIABLES}
    excluded = _get_excluded_states(session)
    zips = session.query(ZipData).filter(~ZipData.state.in_(excluded)).all()
    fmr_lookup = _build_fmr_lookup(session)

    results = []
    for z in zips:
        fmr = fmr_lookup.get(z.zip_code)
        data_dict = _zip_to_data_dict(z, fmr)
        score_result = score_zip(data_dict, weights)
        results.append(_build_result(z, score_result))

    # Filter by minimum data completeness (default 4/6)
    results = [r for r in results if _completeness_count(r["data_completeness"]) >= 4]

    results.sort(
        key=lambda r: r["composite_score"] if r["composite_score"] is not None else -1,
        reverse=True,
    )

    # Paginate — first 50
    page_size = 50
    page_results = results[:page_size]

    pipeline_runs = _get_pipeline_freshness(session)

    # Get all unique states in the data (excluding non-continental)
    all_states = sorted({
        r[0] for r in session.query(ZipData.state).distinct().all()
        if r[0] and r[0] not in NON_CONTINENTAL_STATES
    })
    # Default included = all states minus regulatory exclusions
    reg_excluded = {r.state_code for r in session.query(StateRegulation).filter(StateRegulation.is_excluded == True).all()}
    included_states = [s for s in all_states if s not in reg_excluded]

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "results": page_results,
            "variables": SCORING_VARIABLES,
            "included_states": set(included_states),
            "all_states": all_states,
            "count": len(results),
            "page": 1,
            "page_size": page_size,
            "total_pages": (len(results) + page_size - 1) // page_size,
            "min_completeness": 4,
            "pipeline_runs": pipeline_runs,
        },
    )


@app.get("/api/scores")
def get_scores(
    request: Request,
    budget_min: float | None = Query(None),
    budget_max: float | None = Query(None),
    include_states: str | None = Query(None),
    min_completeness: int = Query(4, ge=0, le=7),
    f_min_score: float | None = Query(None),
    f_min_rtp: float | None = Query(None),
    f_max_vacancy: float | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=10, le=200),
    session: Session = Depends(get_db),
):
    """Return ranked list of scored ZIPs. Returns HTML partial for HTMX, JSON otherwise."""
    params = dict(request.query_params)
    weights = _parse_weights(params)
    ranges = _parse_ranges(params)

    # State filtering: include_states is a positive list of states to show
    query = session.query(ZipData).filter(~ZipData.state.in_(NON_CONTINENTAL_STATES))
    if include_states:
        included = set(include_states.split(","))
        query = query.filter(ZipData.state.in_(included))
    else:
        # Default: exclude regulatory states
        excluded = _get_excluded_states(session)
        query = query.filter(~ZipData.state.in_(excluded))

    if budget_min is not None:
        query = query.filter(
            ((ZipData.zillow_home_value != None) & (ZipData.zillow_home_value >= budget_min))
            | (
                (ZipData.zillow_home_value == None)
                & (ZipData.median_home_value != None)
                & (ZipData.median_home_value >= budget_min)
            )
        )
    if budget_max is not None:
        query = query.filter(
            ((ZipData.zillow_home_value != None) & (ZipData.zillow_home_value <= budget_max))
            | (
                (ZipData.zillow_home_value == None)
                & (ZipData.median_home_value != None)
                & (ZipData.median_home_value <= budget_max)
            )
        )

    zips = query.all()
    fmr_lookup = _build_fmr_lookup(session)

    results = []
    for z in zips:
        fmr = fmr_lookup.get(z.zip_code)
        data_dict = _zip_to_data_dict(z, fmr)
        score_result = score_zip(data_dict, weights, ranges)
        results.append(_build_result(z, score_result))

    # Filter by minimum data completeness
    results = [r for r in results if _completeness_count(r["data_completeness"]) >= min_completeness]

    # Hard cutoff filters
    if f_min_score is not None:
        results = [r for r in results if r["composite_score"] is not None and r["composite_score"] >= f_min_score]
    if f_min_rtp is not None:
        results = [r for r in results if r["rent_to_price_ratio"] is not None and r["rent_to_price_ratio"] >= f_min_rtp]
    if f_max_vacancy is not None:
        results = [r for r in results if r["vacancy_rate"] is not None and r["vacancy_rate"] <= f_max_vacancy]

    results.sort(
        key=lambda r: r["composite_score"] if r["composite_score"] is not None else -1,
        reverse=True,
    )

    # Paginate
    total_count = len(results)
    total_pages = max(1, (total_count + page_size - 1) // page_size)
    start = (page - 1) * page_size
    page_results = results[start : start + page_size]

    # HTMX requests get HTML partial, others get JSON
    if request.headers.get("HX-Request"):
        return templates.TemplateResponse(
            request, "partials/results_table.html",
            {
                "results": page_results,
                "count": total_count,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
                "min_completeness": min_completeness,
                "rank_offset": start,
            },
        )

    return {"results": page_results, "count": total_count, "page": page, "total_pages": total_pages}


@app.get("/api/zip/{code}")
def get_zip_detail(
    code: str,
    request: Request,
    session: Session = Depends(get_db),
):
    """Return ZIP detail. Returns HTML partial for HTMX, JSON otherwise."""
    z = session.query(ZipData).filter_by(zip_code=code).first()
    if not z:
        raise HTTPException(status_code=404, detail=f"ZIP {code} not found")

    params = dict(request.query_params)
    weights = _parse_weights(params)
    ranges = _parse_ranges(params)

    fmr = (
        session.query(HudFmr)
        .filter_by(zip_code=code)
        .order_by(HudFmr.fiscal_year.desc())
        .first()
    )

    data_dict = _zip_to_data_dict(z, fmr)
    score_result = score_zip(data_dict, weights, ranges)

    fmr_dict = None
    rent_confidence = None
    section_8_ratio = None
    if fmr:
        fmr_dict = {
            "fiscal_year": fmr.fiscal_year,
            "br0": fmr.br0, "br1": fmr.br1, "br2": fmr.br2,
            "br3": fmr.br3, "br4": fmr.br4,
            "smallarea_status": fmr.smallarea_status,
        }
        if z.zillow_rent and fmr.br3:
            rent_confidence = abs(z.zillow_rent - fmr.br3) / fmr.br3 * 100
        if z.zillow_rent and z.zillow_rent > 0 and fmr.br3:
            section_8_ratio = fmr.br3 / z.zillow_rent

    renter_pct = None
    if z.owner_occupied and z.renter_occupied:
        total_occ = z.owner_occupied + z.renter_occupied
        if total_occ > 0:
            renter_pct = (z.renter_occupied / total_occ) * 100

    best_home_value = z.zillow_home_value or z.median_home_value
    op_breakdown = None
    if best_home_value:
        tax_rate = z.property_tax_rate or 0.01
        op_breakdown = {
            "property_tax": round(best_home_value * tax_rate, 2),
            "property_tax_rate_pct": round(tax_rate * 100, 2),
            "insurance": z.insurance_annual,
            "maintenance": round(best_home_value * 0.01, 2),
        }

    response_data = {
        "zip_code": z.zip_code,
        "city": z.city,
        "state": z.state,
        "composite_score": score_result["composite_score"],
        "scores": score_result["scores"],
        "data_completeness": score_result["data_completeness"],
        "scores_raw": data_dict,
        "context": {
            "price": z.zillow_home_value or z.median_home_value,
            "rent": z.zillow_rent or z.median_rent,
            "median_income": z.median_income,
            "renter_pct": round(renter_pct, 1) if renter_pct else None,
            "population": z.population,
            "small_mf_pct": z.small_mf_pct,
            "appreciation_5yr": round(z.appreciation_5yr, 2) if z.appreciation_5yr else None,
            "appreciation_10yr": round(z.appreciation_10yr, 2) if z.appreciation_10yr else None,
            "rtp_source": z.rtp_source,
            "zillow_month": z.zillow_month,
            "census_vintage": z.census_vintage,
            "hud_fmr": fmr_dict,
            "rent_confidence_gap_pct": round(rent_confidence, 1) if rent_confidence else None,
            "section_8_ratio": round(section_8_ratio, 2) if section_8_ratio else None,
            "operating_cost_breakdown": op_breakdown,
        },
    }

    # HTMX requests get HTML partial, others get JSON
    if request.headers.get("HX-Request"):
        return templates.TemplateResponse(
            request, "partials/zip_detail.html", response_data,
        )

    return response_data


@app.get("/map", response_class=HTMLResponse)
def map_view(request: Request):
    """Render the interactive map page."""
    return templates.TemplateResponse(request, "map.html", {})


@app.get("/api/map-data")
def get_map_data(request: Request, session: Session = Depends(get_db)):
    """Return ZIP coordinates + composite scores for the map.

    Only includes continental US ZIPs with all 7 scored variables populated.
    """
    import csv

    # Load ZIP coordinates from cached file
    coords_path = BASE_DIR.parent / "data" / "zip_coords.csv"
    if not coords_path.exists():
        return []

    coord_lookup: dict[str, tuple[float, float]] = {}
    with open(coords_path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            z = row.get("ZIP", "").strip().zfill(5)
            lat = row.get("LAT", "").strip()
            lng = row.get("LNG", "").strip()
            if z and lat and lng:
                coord_lookup[z] = (float(lat), float(lng))

    # Query continental US ZIPs only
    excluded = _get_excluded_states(session)
    zips = session.query(ZipData).filter(~ZipData.state.in_(excluded)).all()

    # Use custom weights/ranges from URL params if provided, otherwise defaults
    params = dict(request.query_params)
    weights = _parse_weights(params)
    ranges = _parse_ranges(params)
    fmr_lookup = _build_fmr_lookup(session)

    results = []
    for z in zips:
        coords = coord_lookup.get(z.zip_code)
        if not coords:
            continue

        fmr = fmr_lookup.get(z.zip_code)
        data_dict = _zip_to_data_dict(z, fmr)
        score_result = score_zip(data_dict, weights, ranges)

        # Only include ZIPs with all 7 scored variables
        if _completeness_count(score_result["data_completeness"]) < 7:
            continue

        results.append({
            "zip": z.zip_code,
            "lat": coords[0],
            "lng": coords[1],
            "state": z.state,
            "city": z.city,
            "composite_score": score_result["composite_score"],
            "rtp": round(z.rent_to_price_ratio, 3) if z.rent_to_price_ratio else None,
            "rtp_source": z.rtp_source,
            "vacancy": z.vacancy_rate,
            "rent": z.zillow_rent,
            "value": z.zillow_home_value,
        })

    return results
