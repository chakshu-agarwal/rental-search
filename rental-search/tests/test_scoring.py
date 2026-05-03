from rental_screener.scoring import band_score, score_zip, composite_score


class TestBandScore:
    def test_value_in_ideal_range_scores_100(self):
        assert band_score(0.9, ideal_min=0.8, ideal_max=1.0, score_min=0.3, score_max=1.6) == 100.0

    def test_value_at_ideal_min_scores_100(self):
        assert band_score(0.8, ideal_min=0.8, ideal_max=1.0, score_min=0.3, score_max=1.6) == 100.0

    def test_value_at_ideal_max_scores_100(self):
        assert band_score(1.0, ideal_min=0.8, ideal_max=1.0, score_min=0.3, score_max=1.6) == 100.0

    def test_value_below_ideal_decays_linearly(self):
        result = band_score(0.55, ideal_min=0.8, ideal_max=1.0, score_min=0.3, score_max=1.6)
        assert abs(result - 50.0) < 0.01

    def test_value_above_ideal_decays_linearly(self):
        result = band_score(1.3, ideal_min=0.8, ideal_max=1.0, score_min=0.3, score_max=1.6)
        assert abs(result - 50.0) < 0.01

    def test_value_at_score_min_scores_0(self):
        assert band_score(0.3, ideal_min=0.8, ideal_max=1.0, score_min=0.3, score_max=1.6) == 0.0

    def test_value_at_score_max_scores_0(self):
        assert band_score(1.6, ideal_min=0.8, ideal_max=1.0, score_min=0.3, score_max=1.6) == 0.0

    def test_value_beyond_score_min_scores_0(self):
        assert band_score(0.1, ideal_min=0.8, ideal_max=1.0, score_min=0.3, score_max=1.6) == 0.0

    def test_value_beyond_score_max_scores_0(self):
        assert band_score(2.0, ideal_min=0.8, ideal_max=1.0, score_min=0.3, score_max=1.6) == 0.0

    def test_none_returns_none(self):
        assert band_score(None, ideal_min=0.8, ideal_max=1.0, score_min=0.3, score_max=1.6) is None


class TestScoreZip:
    def test_scores_all_variables(self):
        zip_data = {
            "rent_to_price_ratio": 0.9,
            "job_growth_pct": 3.0,
            "rental_vacancy_rate": 4.0,
            "appreciation_10yr": 5.0,
            "operating_cost_pct": 30.0,
            "rent_to_income_pct": 22.0,
            "population_growth_pct": 1.5,
        }
        weights = {
            "rent_to_price_ratio": 20, "job_growth_pct": 18, "vacancy_rate": 14,
            "appreciation_10yr": 12, "operating_cost_pct": 12, "rent_to_income_pct": 10,
            "population_growth_pct": 8, "small_mf_pct": 0, "section_8_viability": 0,
        }
        result = score_zip(zip_data, weights)
        assert result["composite_score"] == 100.0
        assert result["data_completeness"] == "7/7"
        assert result["scores"]["rent_to_price_ratio"] == 100.0

    def test_missing_data_excluded_from_composite(self):
        zip_data = {
            "rent_to_price_ratio": 0.9,
            "job_growth_pct": None,
            "rental_vacancy_rate": 4.0,
        }
        weights = {
            "rent_to_price_ratio": 20, "job_growth_pct": 18, "vacancy_rate": 14,
            "appreciation_10yr": 0, "operating_cost_pct": 0, "rent_to_income_pct": 0,
            "population_growth_pct": 0, "small_mf_pct": 0, "section_8_viability": 0,
        }
        result = score_zip(zip_data, weights)
        assert result["composite_score"] == 100.0
        assert result["data_completeness"] == "2/3"
        assert result["scores"]["job_growth_pct"] is None

    def test_zero_weight_excluded_from_composite(self):
        zip_data = {
            "rent_to_price_ratio": 0.9,
            "small_mf_pct": 15.0,
        }
        weights = {
            "rent_to_price_ratio": 20, "job_growth_pct": 0, "vacancy_rate": 0,
            "appreciation_10yr": 0, "operating_cost_pct": 0, "rent_to_income_pct": 0,
            "population_growth_pct": 0, "small_mf_pct": 0, "section_8_viability": 0,
        }
        result = score_zip(zip_data, weights)
        assert result["composite_score"] == 100.0
        assert result["data_completeness"] == "1/1"

    def test_no_data_returns_none_composite(self):
        zip_data = {}
        weights = {
            "rent_to_price_ratio": 20, "job_growth_pct": 18, "vacancy_rate": 14,
            "appreciation_10yr": 12, "operating_cost_pct": 12, "rent_to_income_pct": 10,
            "population_growth_pct": 8, "small_mf_pct": 0, "section_8_viability": 0,
        }
        result = score_zip(zip_data, weights)
        assert result["composite_score"] is None
        assert result["data_completeness"] == "0/7"


class TestCompositeScore:
    def test_weighted_average(self):
        scores = {"a": 80.0, "b": 60.0}
        weights = {"a": 3, "b": 1}
        assert composite_score(scores, weights) == 75.0

    def test_skips_none_scores(self):
        scores = {"a": 80.0, "b": None}
        weights = {"a": 3, "b": 1}
        assert composite_score(scores, weights) == 80.0

    def test_skips_zero_weights(self):
        scores = {"a": 80.0, "b": 60.0}
        weights = {"a": 3, "b": 0}
        assert composite_score(scores, weights) == 80.0

    def test_all_none_returns_none(self):
        scores = {"a": None, "b": None}
        weights = {"a": 3, "b": 1}
        assert composite_score(scores, weights) is None
