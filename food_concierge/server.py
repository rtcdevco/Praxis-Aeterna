"""Food Concierge MCP server — thin tool wrappers over the logic modules.

Run with `python -m food_concierge.server` (stdio transport); register that
command in Claude Desktop's claude_desktop_config.json. See the README's
"AI Food Concierge (MCP)" section.

No `from __future__ import annotations` here: the MCP SDK inspects real
annotation objects to build tool schemas, and PEP 563 stringizing breaks that.
"""

import functools
import json
import threading

import httpx
from mcp.server.mcpserver import MCPServer

from config import settings
from food_concierge import links, places, ranking
from food_concierge.store import ProfileStore

mcp = MCPServer("food-concierge")

_store: ProfileStore | None = None
_store_lock = threading.Lock()


def _get_store() -> ProfileStore:
    global _store
    with _store_lock:
        if _store is None:
            _store = ProfileStore(settings.FOOD_CONCIERGE_DB_PATH)
        return _store


def _friendly_errors(fn):
    """Tools return error strings instead of raising — the calling model can
    relay them verbatim and act on them, unlike a generic isError traceback."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except RuntimeError as e:  # missing API key from settings.require_*()
            return f"Error: {e}"
        except httpx.HTTPStatusError as e:
            return (
                f"Error: Google Places API returned {e.response.status_code}: "
                f"{e.response.text[:300]}. Check that the Places API (New) is "
                "enabled for your key and the key is unrestricted or restricted "
                "to Places API only."
            )
        except httpx.TransportError as e:
            return f"Error: could not reach Google Places API ({e})."
        except json.JSONDecodeError as e:
            return f"Error: invalid JSON input ({e})."

    return wrapper


@mcp.tool()
@_friendly_errors
def search_restaurants(
    cuisine: str, location: str, max_price_level: int = 2, radius_miles: float = 5.0
) -> str:
    """Search real nearby restaurants via Google Places.

    max_price_level: 1=cheap, 2=moderate, 3=pricey, 4=splurge. Restaurants with
    unknown price level are included. radius_miles is advisory — results are
    localized by the location text. Returns a JSON list with name, address,
    rating, review_count, price_level, open_now, and place_id.
    """
    results = places.search_restaurants(cuisine, location, max_price_level, radius_miles)
    return json.dumps(results, indent=2)


@mcp.tool()
@_friendly_errors
def rank_options(
    options_json: str,
    weight_price: float = 0.3,
    weight_rating: float = 0.4,
    weight_popularity: float = 0.3,
) -> str:
    """Rank restaurant options by weighted score (cheaper/better-rated/more-reviewed
    is higher). Pass the JSON output of search_restaurants. Returns the top 5 with
    a "score" field added."""
    options = json.loads(options_json)
    return json.dumps(ranking.rank_options(options, weight_price, weight_rating,
                                           weight_popularity), indent=2)


@mcp.tool()
@_friendly_errors
def save_preference(key: str, value: str) -> str:
    """Save a user preference. Suggested keys: home_location, favorite_cuisine,
    budget, dietary, delivery_or_pickup, usual_order."""
    _get_store().save_preference(key, value)
    return f"Saved {key} = {value}"


@mcp.tool()
@_friendly_errors
def get_profile() -> str:
    """Get all saved user preferences and the last 5 orders. Call this first when
    the user says things like "get my usual"."""
    return json.dumps(_get_store().get_profile(), indent=2)


@mcp.tool()
@_friendly_errors
def log_order(restaurant: str, item: str, price: float) -> str:
    """Log a completed order to build history."""
    _get_store().log_order(restaurant, item, price)
    return "Order logged."


@mcp.tool()
@_friendly_errors
def prepare_order_links(restaurant_name: str, location: str) -> str:
    """Generate one-tap deep links (DoorDash, Uber Eats, Google Maps) to order
    from a restaurant. The user completes checkout manually — the agent never
    spends money."""
    return json.dumps(links.prepare_order_links(restaurant_name, location), indent=2)


@mcp.tool()
@_friendly_errors
def create_grocery_list(dish: str, servings: int = 2) -> str:
    """Start a homemade-alternative grocery list for a dish. Returns an
    instruction for you (the calling model) to generate the ingredient list and
    persist it with save_grocery_list."""
    return links.grocery_list_prompt(dish, servings)


@mcp.tool()
@_friendly_errors
def save_grocery_list(list_json: str) -> str:
    """Persist a generated grocery list (valid JSON, e.g. an array of
    {item, quantity, estimated_price})."""
    row_id = _get_store().save_grocery_list(list_json)
    return f"Grocery list saved (id {row_id}). Retrieve anytime with get_grocery_lists."


@mcp.tool()
@_friendly_errors
def get_grocery_lists(limit: int = 3) -> str:
    """Get saved grocery lists, newest first."""
    return json.dumps(_get_store().get_grocery_lists(limit), indent=2)


if __name__ == "__main__":
    mcp.run()
