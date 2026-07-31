"""Deterministic weighted scoring of restaurant options. Pure functions, no I/O.

The formula lives in code, not the prompt — deterministic, tunable, testable.
"""

# Unknown price (no priceLevel from Places) scores as the median so it is
# neither punished nor rewarded relative to known-price options.
_UNKNOWN_PRICE_LEVEL = 2

TOP_N = 5


def rank_options(
    options: list[dict],
    weight_price: float = 0.3,
    weight_rating: float = 0.4,
    weight_popularity: float = 0.3,
) -> list[dict]:
    """Score and sort restaurant dicts (as produced by places.search_restaurants).

    price_score  = (5 - price_level) / 4   (cheaper = higher)
    rating_score = rating / 5
    pop_score    = review_count / max review_count in the set
    """
    if not options:
        return []
    max_reviews = max((o.get("review_count") or 0) for o in options)
    ranked = []
    for o in options:
        level = o.get("price_level")
        if level is None:
            level = _UNKNOWN_PRICE_LEVEL
        price_score = (5 - level) / 4
        rating_score = (o.get("rating") or 0.0) / 5
        pop_score = (o.get("review_count") or 0) / max_reviews if max_reviews else 0.0
        scored = dict(o)
        scored["score"] = round(
            weight_price * price_score
            + weight_rating * rating_score
            + weight_popularity * pop_score,
            3,
        )
        ranked.append(scored)
    ranked.sort(key=lambda o: o["score"], reverse=True)
    return ranked[:TOP_N]
