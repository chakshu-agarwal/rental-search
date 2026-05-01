"""FastAPI application — scoring API endpoints.

Endpoints:
    GET /api/scores   — Ranked list of scored ZIPs (JSON)
    GET /api/zip/{code} — Detail view for a single ZIP (JSON)
"""

from fastapi import FastAPI, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from rental_screener.db import get_engine
from rental_screener.models import ZipData, HudFmr, StateRegulation
from rental_screener.config import SCORING_VARIABLES
from rental_screener.scoring import score_zip

app = FastAPI(title="Rental Screener", version="0.1.0")


def get_db():
    engine = get_engine()
    with Session(engine) as session:
        yield session


def _parse_weights(params: dict) -> dict[str, int]:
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
    rows = session.query(StateRegulation).filter(StateRegulation.is_excluded == True).all()
    return {r.state_code for r in rows}


def _zip_to_data_dict(z: ZipData, fmr: HudFmr | None = None) -> dict:
    section_8 = None
    if fmr and fmr.br3 and z.zillow_rent and z.zillow_rent > 0:
        section_8 = fmr.br3 / z.zillow_rent

    return {
        "rent_to_price_ratio": z.rent_to_price_ratio,
        "job_growth_pct": z.job_growth_pct,
        "vacancy_rate": z.vacancy_rate,
        "operating_cost_pct": z.operating_cost_pct,
        "rent_to_income_pct": z.rent_to_income_pct,
        "population_growth_pct": z.population_growth_pct,
        "small_mf_pct": z.small_mf_pct,
        "section_8_viability": section_8,
    }


def _build_result(z: ZipData, score_result: dict) -> dict:
    return {
        "zip_code": z.zip_code,
        "city": z.city,
        "state": z.state,
        "composite_score": score_result["composite_score"],
        "scores": score_result["scores"],
        "data_completeness": score_result["data_completeness"],
        "price": z.zillow_home_value or z.median_home_value,
        "rent": z.zillow_rent or z.median_rent,
        "vacancy_rate": z.vacancy_rate,
        "job_growth_pct": z.job_growth_pct,
        "operating_cost_pct": z.operating_cost_pct,
        "rent_to_price_ratio": z.rent_to_price_ratio,
    }


@app.get("/api/scores")
def get_scores(
    request: Request,
    budget_min: float | None = Query(None),
    budget_max: float | None = Query(None),
    session: Session = Depends(get_db),
):
    weights = _parse_weights(dict(request.query_params))
    excluded = _get_excluded_states(session)

    query = session.query(ZipData).filter(~ZipData.state.in_(excluded))

    if budget_min is not None:
        query = query.filter(
            ((ZipData.zillow_home_value != None) & (ZipData.zillow_home_value >= budget_min)) |
            ((ZipData.zillow_home_value == None) & (ZipData.median_home_value != None) & (ZipData.median_home_value >= budget_min))
        )
    if budget_max is not None:
        query = query.filter(
            ((ZipData.zillow_home_value != None) & (ZipData.zillow_home_value <= budget_max)) |
            ((ZipData.zillow_home_value == None) & (ZipData.median_home_value != None) & (ZipData.median_home_value <= budget_max))
        )

    zips = query.all()

    fmr_lookup: dict[str, HudFmr] = {}
    all_fmrs = session.query(HudFmr).order_by(HudFmr.fiscal_year.desc()).all()
    for fmr in all_fmrs:
        if fmr.zip_code not in fmr_lookup:
            fmr_lookup[fmr.zip_code] = fmr

    results = []
    for z in zips:
        fmr = fmr_lookup.get(z.zip_code)
        data_dict = _zip_to_data_dict(z, fmr)
        score_result = score_zip(data_dict, weights)
        results.append(_build_result(z, score_result))

    results.sort(key=lambda r: r["composite_score"] if r["composite_score"] is not None else -1, reverse=True)

    return {"results": results, "count": len(results)}


@app.get("/api/zip/{code}")
def get_zip_detail(
    code: str,
    request: Request,
    session: Session = Depends(get_db),
):
    z = session.query(ZipData).filter_by(zip_code=code).first()
    if not z:
        raise HTTPException(status_code=404, detail=f"ZIP {code} not found")

    weights = _parse_weights(dict(request.query_params))

    fmr = (
        session.query(HudFmr)
        .filter_by(zip_code=code)
        .order_by(HudFmr.fiscal_year.desc())
        .first()
    )

    data_dict = _zip_to_data_dict(z, fmr)
    score_result = score_zip(data_dict, weights)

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
        op_breakdown = {
            "property_tax": round(best_home_value * 0.01, 2),
            "insurance": z.insurance_annual,
            "maintenance": round(best_home_value * 0.01, 2),
        }

    return {
        "zip_code": z.zip_code,
        "city": z.city,
        "state": z.state,
        "composite_score": score_result["composite_score"],
        "scores": score_result["scores"],
        "data_completeness": score_result["data_completeness"],
        "context": {
            "price": z.zillow_home_value or z.median_home_value,
            "rent": z.zillow_rent or z.median_rent,
            "median_income": z.median_income,
            "renter_pct": round(renter_pct, 1) if renter_pct else None,
            "population": z.population,
            "hud_fmr": fmr_dict,
            "rent_confidence_gap_pct": round(rent_confidence, 1) if rent_confidence else None,
            "section_8_ratio": round(section_8_ratio, 2) if section_8_ratio else None,
            "operating_cost_breakdown": op_breakdown,
        },
    }
