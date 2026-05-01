"""Band scoring engine for rental investment screening.

Pure functions — no database dependency.
"""

from rental_screener.config import SCORING_VARIABLES


def band_score(
    value: float | None,
    ideal_min: float,
    ideal_max: float,
    score_min: float,
    score_max: float,
) -> float | None:
    if value is None:
        return None
    if ideal_min <= value <= ideal_max:
        return 100.0
    elif value < ideal_min:
        return max(0.0, 100.0 * (1 - (ideal_min - value) / (ideal_min - score_min)))
    else:
        return max(0.0, 100.0 * (1 - (value - ideal_max) / (score_max - ideal_max)))


def composite_score(
    scores: dict[str, float | None],
    weights: dict[str, int | float],
) -> float | None:
    weighted_sum = 0.0
    weight_sum = 0.0
    for key, score in scores.items():
        w = weights.get(key, 0)
        if score is not None and w > 0:
            weighted_sum += score * w
            weight_sum += w
    if weight_sum == 0:
        return None
    return round(weighted_sum / weight_sum, 2)


def score_zip(
    zip_data: dict,
    weights: dict[str, int | float],
    ranges: dict[str, dict] | None = None,
) -> dict:
    ranges = ranges or {}
    scores = {}
    active_count = 0
    has_data_count = 0

    for var in SCORING_VARIABLES:
        key = var["key"]
        w = weights.get(key, 0)

        if w <= 0:
            continue

        active_count += 1

        db_field = var["db_field"]
        value = zip_data.get(db_field) if db_field else zip_data.get(key)

        r = ranges.get(key, {})
        ideal_min = r.get("ideal_min", var["ideal_min"])
        ideal_max = r.get("ideal_max", var["ideal_max"])
        score_min = r.get("score_min", var["score_min"])
        score_max = r.get("score_max", var["score_max"])

        score = band_score(value, ideal_min, ideal_max, score_min, score_max)
        scores[key] = score

        if score is not None:
            has_data_count += 1

    comp = composite_score(scores, weights)

    return {
        "composite_score": comp,
        "scores": scores,
        "data_completeness": f"{has_data_count}/{active_count}",
    }
