"""Default scoring configuration.

Defines the 8 scored variables with default weights, ideal ranges, and score ranges.
"""

SCORING_VARIABLES: list[dict] = [
    {
        "key": "rent_to_price_ratio",
        "label": "Rent-to-Price Ratio (%)",
        "db_field": "rent_to_price_ratio",
        "default_weight": 25,
        "ideal_min": 0.8,
        "ideal_max": 1.0,
        "score_min": 0.3,
        "score_max": 1.6,
    },
    {
        "key": "job_growth_pct",
        "label": "Job Growth YoY (%)",
        "db_field": "job_growth_pct",
        "default_weight": 18,
        "ideal_min": 2.0,
        "ideal_max": 5.0,
        "score_min": -2.0,
        "score_max": 6.0,
    },
    {
        "key": "vacancy_rate",
        "label": "Vacancy Rate (%)",
        "db_field": "vacancy_rate",
        "default_weight": 14,
        "ideal_min": 3.0,
        "ideal_max": 5.0,
        "score_min": 1.0,
        "score_max": 14.0,
    },
    {
        "key": "operating_cost_pct",
        "label": "Operating Cost (% of rent)",
        "db_field": "operating_cost_pct",
        "default_weight": 12,
        "ideal_min": 20.0,
        "ideal_max": 38.0,
        "score_min": 15.0,
        "score_max": 60.0,
    },
    {
        "key": "rent_to_income_pct",
        "label": "Rent-to-Income (%)",
        "db_field": "rent_to_income_pct",
        "default_weight": 7,
        "ideal_min": 18.0,
        "ideal_max": 27.0,
        "score_min": 12.0,
        "score_max": 40.0,
    },
    {
        "key": "population_growth_pct",
        "label": "Population Growth (%)",
        "db_field": "population_growth_pct",
        "default_weight": 6,
        "ideal_min": 0.5,
        "ideal_max": 3.0,
        "score_min": -2.0,
        "score_max": 4.0,
    },
    {
        "key": "small_mf_pct",
        "label": "Small MF Housing Stock (%)",
        "db_field": "small_mf_pct",
        "default_weight": 0,
        "ideal_min": 8.0,
        "ideal_max": 20.0,
        "score_min": 0.0,
        "score_max": 40.0,
    },
    {
        "key": "section_8_viability",
        "label": "Section 8 Viability (FMR/market)",
        "db_field": None,
        "default_weight": 0,
        "ideal_min": 0.85,
        "ideal_max": 1.1,
        "score_min": 0.5,
        "score_max": 1.5,
    },
]

DEFAULT_EXCLUDED_STATES: set[str] = {"CA", "NY", "OR", "NJ", "MD", "DC", "MN", "ME"}

DEFAULT_BUDGET: dict = {
    "min": None,
    "max": None,
}
