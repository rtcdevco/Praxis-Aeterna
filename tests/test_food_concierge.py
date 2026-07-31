import json
import threading

import httpx
import pytest

from food_concierge.links import grocery_list_prompt, prepare_order_links
from food_concierge.places import _parse_places, search_restaurants
from food_concierge.ranking import rank_options
from food_concierge.store import ProfileStore

# ---------------------------------------------------------------- ranking


def _option(name, price_level=2, rating=4.0, review_count=100):
    return {
        "name": name,
        "price_level": price_level,
        "rating": rating,
        "review_count": review_count,
    }


def test_rank_options_empty_input():
    assert rank_options([]) == []


def test_rank_options_all_zero_reviews():
    ranked = rank_options([_option("a", review_count=0), _option("b", review_count=0)])
    assert len(ranked) == 2
    for o in ranked:
        # pop term contributes 0, leaving price 0.3*(3/4) + rating 0.4*(4/5)
        assert o["score"] == pytest.approx(0.3 * 0.75 + 0.4 * 0.8, abs=1e-3)


def test_rank_options_default_weights_ordering():
    cheap_loved = _option("cheap_loved", price_level=1, rating=4.5, review_count=200)
    pricey_loved = _option("pricey_loved", price_level=4, rating=4.8, review_count=200)
    cheap_meh = _option("cheap_meh", price_level=1, rating=3.0, review_count=10)
    ranked = rank_options([pricey_loved, cheap_meh, cheap_loved])
    assert [o["name"] for o in ranked] == ["cheap_loved", "pricey_loved", "cheap_meh"]
    # hand-computed winner: 0.3*(4/4) + 0.4*(4.5/5) + 0.3*(200/200)
    assert ranked[0]["score"] == pytest.approx(0.3 + 0.36 + 0.3, abs=1e-3)


def test_rank_options_returns_at_most_five():
    ranked = rank_options([_option(f"r{i}") for i in range(8)])
    assert len(ranked) == 5


def test_rank_options_unknown_price_scored_as_median():
    unknown = rank_options([_option("u", price_level=None)])[0]
    known = rank_options([_option("k", price_level=2)])[0]
    assert unknown["score"] == known["score"]


def test_rank_options_custom_weights_flip_winner():
    # default weights: cheap = 0.3*1.0 + 0.4*0.6 + 0.3 = 0.84 < rated = 0.3*0.75 + 0.4 + 0.3 = 0.925
    cheap = _option("cheap", price_level=1, rating=3.0, review_count=50)
    rated = _option("rated", price_level=2, rating=5.0, review_count=50)
    default = rank_options([cheap, rated])
    price_heavy = rank_options([cheap, rated], weight_price=1.0, weight_rating=0.0,
                               weight_popularity=0.0)
    assert default[0]["name"] == "rated"
    assert price_heavy[0]["name"] == "cheap"


def test_rank_options_does_not_mutate_input():
    original = _option("a")
    rank_options([original])
    assert "score" not in original


# ---------------------------------------------------------------- places parsing


def _place(name, price_level=None, **kwargs):
    p = {
        "displayName": {"text": name},
        "formattedAddress": f"{name} street",
        "rating": kwargs.get("rating", 4.2),
        "userRatingCount": kwargs.get("review_count", 120),
        "currentOpeningHours": {"openNow": True},
        "id": f"place-{name}",
    }
    if price_level:
        p["priceLevel"] = price_level
    for key in kwargs.get("drop", []):
        p.pop(key, None)
    return p


_CANNED_PAYLOAD = {
    "places": [
        _place("cheap", "PRICE_LEVEL_INEXPENSIVE"),
        _place("moderate", "PRICE_LEVEL_MODERATE"),
        _place("pricey", "PRICE_LEVEL_EXPENSIVE"),
        _place("splurge", "PRICE_LEVEL_VERY_EXPENSIVE"),
        _place("mystery", None, drop=["rating", "userRatingCount", "currentOpeningHours"]),
    ]
}


def test_parse_places_maps_price_levels_and_filters():
    parsed = _parse_places(_CANNED_PAYLOAD, max_price_level=2)
    names = [p["name"] for p in parsed]
    assert names == ["cheap", "moderate", "mystery"]  # 3s/4s dropped, unknown kept
    by_name = {p["name"]: p for p in parsed}
    assert by_name["cheap"]["price_level"] == 1
    assert by_name["moderate"]["price_level"] == 2
    assert by_name["mystery"]["price_level"] is None


def test_parse_places_missing_field_defaults():
    (mystery,) = [p for p in _parse_places(_CANNED_PAYLOAD, 4) if p["name"] == "mystery"]
    assert mystery["rating"] == 0.0
    assert mystery["review_count"] == 0
    assert mystery["open_now"] is None
    assert mystery["place_id"] == "place-mystery"


def test_parse_places_all_levels_pass_wide_filter():
    parsed = _parse_places(_CANNED_PAYLOAD, max_price_level=4)
    assert [p["price_level"] for p in parsed] == [1, 2, 3, 4, None]


# ---------------------------------------------------------------- places HTTP


def _mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_search_restaurants_success():
    def handler(request):
        assert request.headers["X-Goog-Api-Key"] == "test-key"
        assert "places.priceLevel" in request.headers["X-Goog-FieldMask"]
        body = json.loads(request.content)
        assert body["textQuery"] == "mexican restaurant near 90210"
        return httpx.Response(200, json=_CANNED_PAYLOAD)

    results = search_restaurants(
        "mexican", "90210", max_price_level=2, api_key="test-key", client=_mock_client(handler)
    )
    assert [r["name"] for r in results] == ["cheap", "moderate", "mystery"]


def test_search_restaurants_http_error_raises():
    def handler(request):
        return httpx.Response(403, json={"error": {"message": "Places API not enabled"}})

    with pytest.raises(httpx.HTTPStatusError):
        search_restaurants("thai", "90210", api_key="test-key", client=_mock_client(handler))


def test_search_restaurants_missing_key_raises_actionable_error(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "GOOGLE_PLACES_KEY", None)
    with pytest.raises(RuntimeError, match="GOOGLE_PLACES_KEY is not set"):
        search_restaurants("thai", "90210")


# ---------------------------------------------------------------- store


@pytest.fixture
def store(tmp_path):
    s = ProfileStore(tmp_path / "food.db")
    yield s
    s.close()


def test_preference_upsert_latest_wins(store):
    store.save_preference("budget", "$15")
    store.save_preference("budget", "$20")
    profile = store.get_profile()
    assert profile["preferences"] == {"budget": "$20"}


def test_profile_returns_five_most_recent_orders(store):
    for i in range(6):
        store.log_order(f"restaurant-{i}", f"item-{i}", 10.0 + i)
    orders = store.get_profile()["recent_orders"]
    assert len(orders) == 5
    assert orders[0]["restaurant"] == "restaurant-5"  # newest first
    assert all(o["restaurant"] != "restaurant-0" for o in orders)


def test_grocery_list_round_trip(store):
    items = [{"item": "tortillas", "quantity": "12", "estimated_price": 3.5}]
    row_id = store.save_grocery_list(json.dumps(items))
    lists = store.get_grocery_lists()
    assert lists[0]["id"] == row_id
    assert lists[0]["items"] == items


def test_grocery_list_rejects_invalid_json(store):
    with pytest.raises(json.JSONDecodeError):
        store.save_grocery_list("not json {")
    assert store.get_grocery_lists() == []


def test_store_reopens_existing_db(tmp_path):
    first = ProfileStore(tmp_path / "food.db")
    first.save_preference("dietary", "no cilantro")
    first.close()
    second = ProfileStore(tmp_path / "food.db")
    assert second.get_profile()["preferences"] == {"dietary": "no cilantro"}
    second.close()


def test_store_concurrent_writes(store):
    errors = []

    def hammer(n):
        try:
            for i in range(25):
                store.save_preference(f"key-{n}-{i}", "v")
                store.log_order(f"r-{n}", f"i-{i}", 1.0)
        except Exception as e:  # noqa: BLE001 - collecting any thread failure
            errors.append(e)

    threads = [threading.Thread(target=hammer, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    profile = store.get_profile()
    assert len(profile["preferences"]) == 4 * 25
    assert len(profile["recent_orders"]) == 5


# ---------------------------------------------------------------- links


def test_prepare_order_links_encodes_special_characters():
    result = prepare_order_links("Joe's Café & Grill", "St. Louis, MO")
    assert result["doordash"].startswith("https://www.doordash.com/search/store/")
    assert result["ubereats"].startswith("https://www.ubereats.com/search?q=")
    assert result["google_maps"].startswith("https://www.google.com/maps/search/?api=1&query=")
    assert "&query=Joe" in result["google_maps"]
    assert "%26" in result["ubereats"]  # & encoded
    assert " " not in "".join(v for k, v in result.items() if k != "note")


def test_grocery_list_prompt_mentions_dish_servings_and_save_tool():
    prompt = grocery_list_prompt("carne asada tacos", 4)
    assert "carne asada tacos" in prompt
    assert "4 servings" in prompt
    assert "save_grocery_list" in prompt
