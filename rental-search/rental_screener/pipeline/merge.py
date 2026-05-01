"""Compute derived ratio columns on zip_data.

Called after all source modules have loaded their raw data. Computes ratios
that depend on fields from multiple sources:
  - rent_to_income_pct: rent (Zillow/Census) + income (Census)
  - population_growth_pct: population + population_prev (Census two vintages)
  - operating_cost_pct: home value (Zillow/Census) + insurance (lookup) + rent
"""

from sqlalchemy.orm import Session

from rental_screener.models import ZipData


def compute_derived_ratios(session: Session) -> dict:
    zips = session.query(ZipData).all()
    count = 0

    for z in zips:
        changed = False

        best_rent = z.zillow_rent or z.median_rent
        if best_rent and z.median_income and z.median_income > 0:
            z.rent_to_income_pct = (best_rent * 12 / z.median_income) * 100
            changed = True

        if z.population and z.population_prev and z.population_prev > 0:
            z.population_growth_pct = (
                (z.population - z.population_prev) / z.population_prev * 100
            )
            changed = True

        best_home_value = z.zillow_home_value or z.median_home_value
        if best_rent and best_home_value and best_home_value > 0:
            annual_rent = best_rent * 12
            if annual_rent > 0:
                property_tax = best_home_value * 0.01
                maintenance = best_home_value * 0.01
                insurance = z.insurance_annual or 0
                total_cost = property_tax + insurance + maintenance
                z.operating_cost_pct = (total_cost / annual_rent) * 100
                changed = True

        if changed:
            count += 1

    session.commit()
    return {"records_processed": count}
