"""Deep-link builders and the grocery prompt-back text. Pure functions, no I/O.

Consumer ordering APIs (DoorDash, Instacart, Kroger) are not publicly available
for personal checkout, so the action layer prepares everything and the human
taps once to pay — the agent never spends money. That trust boundary is
deliberate; don't "upgrade" these links to checkout automation.
"""

from urllib.parse import quote, quote_plus


def prepare_order_links(restaurant_name: str, location: str) -> dict:
    """One-tap search deep links for a restaurant on the major platforms."""
    return {
        "doordash": f"https://www.doordash.com/search/store/{quote(restaurant_name)}",
        "ubereats": f"https://www.ubereats.com/search?q={quote_plus(restaurant_name)}",
        "google_maps": (
            "https://www.google.com/maps/search/?api=1"
            f"&query={quote_plus(f'{restaurant_name} {location}')}"
        ),
        "note": "Tap a link, menu is prefilled by search; complete checkout manually.",
    }


def grocery_list_prompt(dish: str, servings: int) -> str:
    """Instruction returned to the calling model, which generates the actual list.

    The server has no LLM — list content is delegated to the model driving the
    conversation, which then persists it via save_grocery_list. Intentional
    LLM-delegation pattern, not a stub.
    """
    return (
        f"Generate a grocery list for {dish} ({servings} servings) as JSON — an array "
        'of items like {"item": ..., "quantity": ..., "estimated_price": ...} with a '
        "total estimate — then call save_grocery_list with that JSON to persist it."
    )
