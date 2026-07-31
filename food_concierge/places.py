"""Google Places API (New) Text Search client for restaurant lookup."""

import httpx

from config import settings

PLACES_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"

_FIELD_MASK = (
    "places.displayName,places.formattedAddress,places.rating,"
    "places.userRatingCount,places.priceLevel,"
    "places.currentOpeningHours.openNow,places.id"
)

_PRICE_LEVEL_MAP = {
    "PRICE_LEVEL_INEXPENSIVE": 1,
    "PRICE_LEVEL_MODERATE": 2,
    "PRICE_LEVEL_EXPENSIVE": 3,
    "PRICE_LEVEL_VERY_EXPENSIVE": 4,
}
# PRICE_LEVEL_FREE / PRICE_LEVEL_UNSPECIFIED / absent map to None ("unknown") —
# unknown-price places pass the filter rather than being silently dropped.


def _parse_places(payload: dict, max_price_level: int) -> list[dict]:
    """Flatten a Places searchText response, dropping known-price places over budget."""
    results = []
    for p in payload.get("places", []):
        level = _PRICE_LEVEL_MAP.get(p.get("priceLevel", ""))
        if level is not None and level > max_price_level:
            continue
        results.append(
            {
                "name": p.get("displayName", {}).get("text", ""),
                "address": p.get("formattedAddress", ""),
                "rating": p.get("rating", 0.0),
                "review_count": p.get("userRatingCount", 0),
                "price_level": level,
                "open_now": p.get("currentOpeningHours", {}).get("openNow"),
                "place_id": p.get("id"),
            }
        )
    return results


def search_restaurants(
    cuisine: str,
    location: str,
    max_price_level: int = 2,
    radius_miles: float = 5.0,
    *,
    api_key: str | None = None,
    client: httpx.Client | None = None,
) -> list[dict]:
    """Search restaurants near a location via Places Text Search.

    radius_miles is advisory only: text search localizes via the location
    string, and a true radius (locationBias) would need the location geocoded
    to lat/lng first — a second API call not worth it for this MVP.

    Raises RuntimeError if no API key is configured, httpx errors on HTTP
    failure; the MCP tool layer converts these to user-readable strings.
    """
    key = api_key or settings.require_google_places_key()
    headers = {
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": _FIELD_MASK,
        "Content-Type": "application/json",
    }
    body = {
        "textQuery": f"{cuisine} restaurant near {location}",
        "maxResultCount": 10,
    }
    own_client = client is None
    http = client or httpx.Client(timeout=10.0)
    try:
        r = http.post(PLACES_SEARCH_URL, headers=headers, json=body)
        r.raise_for_status()
        payload = r.json()
    finally:
        if own_client:
            http.close()
    return _parse_places(payload, max_price_level)
