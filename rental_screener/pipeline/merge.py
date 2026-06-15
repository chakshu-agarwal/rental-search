"""Compute derived ratio columns on zip_data.

Called after all source modules have loaded their raw data. Computes ratios
that depend on fields from multiple sources:
  - rent_to_price_ratio: Redfin > Zillow > Census for price, Zillow > Census for rent
  - rental_vacancy_rate: vacant_for_rent / (renter_occupied + vacant_for_rent)
  - rent_to_income_pct: rent (Zillow/Census) + income (Census)
  - population_growth_pct: population + population_prev (Census two vintages)
  - operating_cost_pct: home value + insurance + tax rate + rent
"""

from sqlalchemy.orm import Session

from rental_screener.models import ZipData


def compute_derived_ratios(session: Session) -> dict:
    zips = session.query(ZipData).all()
    count = 0

    for z in zips:
        changed = False

        # --- Price source prioritization: Redfin > Zillow > Census ---
        best_price = z.redfin_sale_price or z.zillow_home_value or z.median_home_value
        if z.redfin_sale_price:
            z.price_source = "redfin"
        elif z.zillow_home_value:
            z.price_source = "zillow"
        elif z.median_home_value:
            z.price_source = "census"
        else:
            z.price_source = None

        # --- Rent source: Zillow > Census ---
        best_rent = z.zillow_rent or z.median_rent

        # --- rent_to_price_ratio ---
        if best_rent and best_price and best_price > 0:
            z.rent_to_price_ratio = (best_rent / best_price) * 100
            z.rtp_source = "zillow" if z.zillow_rent else "census"
            changed = True

        # --- rental_vacancy_rate ---
        if z.vacant_for_rent is not None and z.renter_occupied is not None:
            total_rental = z.renter_occupied + z.vacant_for_rent
            if total_rental > 0:
                z.rental_vacancy_rate = (z.vacant_for_rent / total_rental) * 100
                changed = True

        # --- vacancy_rate (total, kept as context) ---
        total = z.total_housing_units
        vacant = z.vacant_units
        if total and total > 0 and vacant is not None:
            z.vacancy_rate = (vacant / total) * 100
            changed = True

        # --- rent_to_income_pct ---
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
        if best_rent and best_price and best_price > 0:
            annual_rent = best_rent * 12
            if annual_rent > 0:
                tax_rate = z.property_tax_rate or 0.01
                property_tax = best_price * tax_rate
                maintenance = best_price * 0.01
                insurance = z.insurance_annual or 0
                total_cost = property_tax + insurance + maintenance
                z.operating_cost_pct = (total_cost / annual_rent) * 100
                changed = True

        if changed:
            count += 1

    session.commit()
    return {"records_processed": count}
