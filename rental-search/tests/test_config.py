from rental_screener.config import SCORING_VARIABLES, DEFAULT_EXCLUDED_STATES, DEFAULT_BUDGET, NON_CONTINENTAL_STATES


def test_scoring_variables_has_all_nine():
    assert len(SCORING_VARIABLES) == 9
    keys = {v["key"] for v in SCORING_VARIABLES}
    assert keys == {
        "rent_to_price_ratio", "job_growth_pct", "vacancy_rate",
        "appreciation_10yr", "operating_cost_pct", "rent_to_income_pct",
        "population_growth_pct", "small_mf_pct", "section_8_viability",
    }


def test_scoring_variable_fields():
    for v in SCORING_VARIABLES:
        assert "key" in v
        assert "label" in v
        assert "default_weight" in v
        assert "ideal_min" in v
        assert "ideal_max" in v
        assert "score_min" in v
        assert "score_max" in v
        assert "db_field" in v
        assert v["score_min"] < v["ideal_min"] <= v["ideal_max"] < v["score_max"]


def test_default_weights_sum():
    """Active weights (weight > 0) sum to 94."""
    total = sum(v["default_weight"] for v in SCORING_VARIABLES if v["default_weight"] > 0)
    assert total == 94


def test_default_excluded_states():
    assert DEFAULT_EXCLUDED_STATES == {"CA", "NY", "OR", "NJ", "MD", "DC", "MN", "ME"}


def test_non_continental_states():
    assert NON_CONTINENTAL_STATES == {"AK", "HI", "PR", "VI", "GU", "AS", "MP"}


def test_default_budget():
    assert DEFAULT_BUDGET["min"] is None
    assert DEFAULT_BUDGET["max"] is None
