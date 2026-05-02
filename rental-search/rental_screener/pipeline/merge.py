"""Compute derived ratio columns on zip_data.

Called after all source modules have loaded their raw data. Computes ratios
that depend on fields from multiple sources:
  - rent_to_price_ratio: Zillow preferred, Census rent as fallback (flagged)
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

        # --- rent_to_price_ratio with Census fallback ---
        # If Zillow already computed R/P (in zillow.py), keep it with "zillow" source.
        # If not, try Census rent as fallback.
        if z.rent_to_price_ratio is None or z.rtp_source is None:
            best_home_value = z.zillow_home_value or z.median_home_value
            if z.zillow_rent and best_home_value and best_home_value > 0:
                z.rent_to_price_ratio = (z.zillow_rent / best_home_value) * 100
                z.rtp_source = "zillow"
                changed = True
            elif z.median_rent and best_home_value and best_home_value > 0:
                z.rent_to_price_ratio = (z.median_rent / best_home_value) * 100
                z.rtp_source = "census"
                changed = True

        # --- rent_to_income_pct ---
        best_rent = z.zillow_rent or z.median_rent
        if best_rent and z.median_income and z.median_income > 0:
            z.rent_to_income_pct = (best_rent * 12 / z.median_income) * 100
            changed = True

        # --- population_growth_pct ---
        if z.population and z.population_prev and z.population_prev > 0:
            z.population_growth_pct = (
                (z.population - z.population_prev) / z.population_prev * 100
            )
            changed = True

        # --- operating_cost_pct ---
        best_home_value = z.zillow_home_value or z.median_home_value
        if best_rent and best_home_value and best_home_value > 0:
            annual_rent = best_rent * 12
            if annual_rent > 0:
                tax_rate = z.property_tax_rate or 0.01  # Fall back to 1% if no state rate
                property_tax = best_home_value * tax_rate
                maintenance = best_home_value * 0.01
                insurance = z.insurance_annual or 0
                total_cost = property_tax + insurance + maintenance
                z.operating_cost_pct = (total_cost / annual_rent) * 100
                changed = True

        if changed:
            count += 1

    session.commit()
    return {"records_processed": count}
