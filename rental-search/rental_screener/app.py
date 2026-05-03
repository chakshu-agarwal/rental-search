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
        "rental_vacancy_rate": z.rental_vacancy_rate,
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


def _apply_market_size_filter(query, market_size: str = "standard"):
    """Apply minimum market size filter to a ZipData query."""
    if market_size == "standard":
        query = query.filter(
            (ZipData.redfin_homes_sold != None) & (ZipData.redfin_homes_sold >= 5),
            (ZipData.renter_occupied != None) & (ZipData.renter_occupied >= 200),
            (ZipData.population != None) & (ZipData.population >= 5000),
        )
    return query


def _build_market_health(z: ZipData, score_result: dict, renter_pct: float | None) -> dict:
    """Build Market Health narrative from composite score + Redfin context.

    Not a separate scoring system — explains the composite score in plain language
    and adds real-time Redfin market context.
    """
    composite = score_result["composite_score"]
    scores = score_result["scores"]

    if composite is None:
        return {"summary": "Insufficient data to assess market health."}

    # Determine label
    if composite >= 80:
        label = "Strong Candidate"
    elif composite >= 60:
        label = "Moderate Potential"
    else:
        label = "Below Target"

    # Find top strengths and weaknesses from individual scores
    scored_items = [(k, v) for k, v in scores.items() if v is not None]
    scored_items.sort(key=lambda x: x[1], reverse=True)

    # Variable labels for narrative
    var_labels = {
        "rent_to_price_ratio": "cash flow (R/P ratio)",
        "job_growth_pct": "job growth",
        "vacancy_rate": "rental vacancy",
        "appreciation_10yr": "10-year appreciation",
        "operating_cost_pct": "operating costs",
        "rent_to_income_pct": "rent affordability",
        "population_growth_pct": "population growth",
    }

    parts = []

    # Mention top 2-3 strengths
    strengths = [var_labels.get(k, k) for k, v in scored_items[:3] if v >= 70]
    if strengths:
        parts.append(f"Strong on {', '.join(strengths)}.")

    # Mention weaknesses (score < 40)
    weaknesses = [(var_labels.get(k, k), v) for k, v in scored_items if v < 40]
    if weaknesses:
        weak_names = [w[0] for w in weaknesses[:2]]
        parts.append(f"Watch: weak {', '.join(weak_names)}.")

    # Renter % context
    if renter_pct:
        if renter_pct >= 50:
            parts.append(f"Renter-heavy area ({renter_pct:.0f}%) — established rental market but many competing landlords.")
        elif renter_pct <= 30:
            parts.append(f"Owner-dominant area ({renter_pct:.0f}% renter) — your rental would be scarce, giving pricing power.")
        else:
            parts.append(f"Balanced renter mix ({renter_pct:.0f}%).")

    # Redfin real-time context — with analytical insight, not just facts
    if z.redfin_dom is not None or z.redfin_months_supply is not None:
        # Determine overall market temperature
        signals_hot = 0
        signals_cold = 0
        if z.redfin_dom is not None:
            if z.redfin_dom < 20:
                signals_hot += 1
            elif z.redfin_dom > 45:
                signals_cold += 1
        if z.redfin_months_supply is not None:
            if z.redfin_months_supply < 3:
                signals_hot += 1
            elif z.redfin_months_supply > 6:
                signals_cold += 1
        if z.redfin_sale_to_list is not None:
            if z.redfin_sale_to_list > 1.0:
                signals_hot += 1
            elif z.redfin_sale_to_list < 0.97:
                signals_cold += 1

        if signals_hot >= 2:
            market_temp = "hot"
            insight = (
                f"Current sales market is hot — homes sell in {z.redfin_dom} days"
                if z.redfin_dom else "Current sales market is hot"
            )
            insight += ". Strong demand likely means easy tenant placement, but expect purchase competition and potential bidding wars."
        elif signals_cold >= 2:
            market_temp = "soft"
            insight = (
                f"Current sales market is soft — homes sit for {z.redfin_dom} days"
                if z.redfin_dom else "Current sales market is soft"
            )
            if z.redfin_months_supply and z.redfin_months_supply > 6:
                insight += f" with {z.redfin_months_supply:.1f} months of inventory"
            insight += ". This may signal weakening rental demand — some sellers may convert to landlords, increasing rental competition. Good for negotiating purchase price, but validate rental demand before committing."
        else:
            market_temp = "balanced"
            insight = (
                f"Current sales market is balanced — homes take {z.redfin_dom} days to sell"
                if z.redfin_dom else "Current sales market is balanced"
            )
            insight += ". Reasonable conditions to buy and negotiate. Rental demand should be steady."

        if z.redfin_sale_to_list is not None:
            if z.redfin_sale_to_list > 1.0:
                insight += f" Homes selling above asking ({z.redfin_sale_to_list:.0%} of list price)."
            elif z.redfin_sale_to_list < 0.95:
                insight += f" Homes selling well below asking ({z.redfin_sale_to_list:.0%} of list price) — room to negotiate."

        parts.append(insight)

    # Flag divergence between Census (lagging) and Redfin (current)
    if z.rental_vacancy_rate is not None and z.redfin_months_supply is not None:
        if z.rental_vacancy_rate < 5 and z.redfin_months_supply > 6:
            parts.append("Note: Census (2020-2024 avg) shows low rental vacancy, but current sales market indicates softening. Recent shift possible.")
        elif z.rental_vacancy_rate > 10 and z.redfin_months_supply < 3:
            parts.append("Note: Census shows high vacancy, but current sales market is hot. Market may be recovering.")

    # Supply trend warnings
    if z.redfin_new_listings_yoy is not None and z.redfin_new_listings_yoy > 0.20:
        parts.append(f"New listings up {z.redfin_new_listings_yoy:.0%} YoY — significant new supply entering the market.")
    if z.redfin_inventory_yoy is not None and z.redfin_inventory_yoy > 0.30:
        parts.append(f"Inventory growing {z.redfin_inventory_yoy:.0%} YoY — supply accumulating faster than absorption.")

    # Thin market warning
    if z.redfin_homes_sold is not None and z.redfin_homes_sold < 10:
        parts.append(f"Caution: Only {z.redfin_homes_sold} home sales recorded in this 90-day period — median price based on thin data. Verify pricing with local agents.")
    elif z.redfin_homes_sold is None or z.redfin_sale_price is None:
        parts.append("Note: No Redfin sales data available. Price based on Zillow model estimate, which may not reflect current market conditions.")

    summary = " ".join(parts) if parts else f"Score {composite:.0f} — limited context available."

    return {"summary": summary, "label": label}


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
    """Render the screener page with initial scored data."""
    weights = {v["key"]: v["default_weight"] for v in SCORING_VARIABLES}
    excluded = _get_excluded_states(session)
    query = session.query(ZipData).filter(~ZipData.state.in_(excluded))
    query = _apply_market_size_filter(query, "standard")
    zips = query.all()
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
    market_size: str = Query("standard"),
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

    # Market size filter
    query = _apply_market_size_filter(query, market_size)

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

    # Build Market Health narrative
    market_health = _build_market_health(z, score_result, renter_pct)

    # Get property type breakdowns from Redfin
    from rental_screener.models import RedfenPropertyType
    property_types = (
        session.query(RedfenPropertyType)
        .filter_by(zip_code=code)
        .all()
    )
    pt_list = [
        {
            "type": pt.property_type,
            "sale_price": pt.median_sale_price,
            "list_price": pt.median_list_price,
            "dom": pt.median_dom,
            "homes_sold": pt.homes_sold,
            "appreciation_5yr": pt.appreciation_5yr,
            "appreciation_10yr": pt.appreciation_10yr,
        }
        for pt in property_types
    ] if property_types else []

    response_data = {
        "zip_code": z.zip_code,
        "city": z.city,
        "state": z.state,
        "composite_score": score_result["composite_score"],
        "scores": score_result["scores"],
        "data_completeness": score_result["data_completeness"],
        "scores_raw": data_dict,
        "context": {
            "price": z.redfin_sale_price or z.zillow_home_value or z.median_home_value,
            "price_source": z.price_source,
            "redfin_sale_price": z.redfin_sale_price,
            "zillow_home_value": z.zillow_home_value,
            "rent": z.zillow_rent or z.median_rent,
            "rtp_source": z.rtp_source,
            "median_income": z.median_income,
            "renter_pct": round(renter_pct, 1) if renter_pct else None,
            "population": z.population,
            "small_mf_pct": z.small_mf_pct,
            "appreciation_5yr": round(z.appreciation_5yr, 2) if z.appreciation_5yr else None,
            "appreciation_10yr": round(z.appreciation_10yr, 2) if z.appreciation_10yr else None,
            "rental_vacancy_rate": round(z.rental_vacancy_rate, 1) if z.rental_vacancy_rate else None,
            "vacancy_rate": round(z.vacancy_rate, 1) if z.vacancy_rate else None,
            "zillow_month": z.zillow_month,
            "census_vintage": z.census_vintage,
            "redfin_dom": z.redfin_dom,
            "redfin_months_supply": z.redfin_months_supply,
            "redfin_sale_to_list": z.redfin_sale_to_list,
            "redfin_inventory": z.redfin_inventory,
            "redfin_new_listings_yoy": z.redfin_new_listings_yoy,
            "redfin_inventory_yoy": z.redfin_inventory_yoy,
            "redfin_period": z.redfin_period,
            "hud_fmr": fmr_dict,
            "rent_confidence_gap_pct": round(rent_confidence, 1) if rent_confidence else None,
            "section_8_ratio": round(section_8_ratio, 2) if section_8_ratio else None,
            "operating_cost_breakdown": op_breakdown,
            "market_health": market_health,
            "property_types": pt_list,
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

    # Query continental US ZIPs with market size filter
    excluded = _get_excluded_states(session)
    query = session.query(ZipData).filter(~ZipData.state.in_(excluded))
    market_size = dict(request.query_params).get("market_size", "standard")
    query = _apply_market_size_filter(query, market_size)
    zips = query.all()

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
