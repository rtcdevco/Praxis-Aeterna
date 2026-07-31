# Build Plan — AI Food Concierge MCP Server (Step 03)

Reference input: a complete step-by-step build guide for an "AI Food Concierge"
MVP (Phases 0–4: environment setup, Places search, ranking engine, memory +
profile, action layer), targeting Claude Desktop as the frontend via a Python
MCP server. No Linear tickets were created for this pass.

## Adaptations from the literal spec

The guide describes a standalone `food-concierge/` folder with its own venv and
a single `server.py`; this repo has firm conventions, so several pieces were
grounded in those rather than implemented literally:

- **Integrated package, not a standalone project** — `food_concierge/` is a
  top-level snake_case package like `vault_connector/`, with config in
  `config/settings.py`, tests in `tests/`, and deps pinned in a requirements
  file. It still runs standalone (`python -m food_concierge.server`) because
  it's never imported by the FastAPI app.
- **`mcp` dep isolated in `requirements-food.txt`** — same precedent as
  `requirements-voice.txt`: the MCP server is a separate stdio process
  launched by Claude Desktop, so the base install, Docker image, and CI never
  need the SDK. Tests import only the logic modules and pass with base
  requirements alone.
- **mcp 2.0 renamed FastMCP** — the guide's `from mcp.server.fastmcp import
  FastMCP` no longer exists in `mcp==2.0.0`; the equivalent is
  `from mcp.server.mcpserver import MCPServer` (same decorator style, same
  stdio `run()`).
- **Logic split out of `server.py`** — tool bodies live in `places.py`,
  `ranking.py`, `store.py`, `links.py` so every behavior is unit-testable
  without an MCP client; `server.py` is only wiring.
- **Tools return error strings, never raise** — a returned
  `"Error: GOOGLE_PLACES_KEY is not set. …"` is something the calling model
  can relay verbatim and act on; a raised exception surfaces as a generic
  `isError` traceback. The key is validated at call time
  (`settings.require_google_places_key()`), never at import, and every
  memory/link tool works with no key at all.
- **One owned SQLite connection + a lock, not connection-per-call** — mirrors
  `observability/metrics_collector.py`, plus a `threading.Lock` because the
  MCP SDK runs sync tools in anyio worker threads (unlike the single-threaded
  FastAPI middleware the pattern came from).
- **`radius_miles` is advisory** — Places Text Search localizes via the
  location string; a true radius (`locationBias`) needs lat/lng, i.e. a
  second geocoding API call. Kept in the signature for guide fidelity,
  documented as advisory in the tool docstring.
- **Unknown price levels pass the filter** — the guide's 1–4 map is silent on
  `PRICE_LEVEL_FREE`/unspecified/absent; these map to `None`, are never
  filtered out, and score as the median (2) in ranking so they're neither
  punished nor rewarded.
- **`create_grocery_list` prompt-back kept deliberately** — the server has no
  LLM; it returns an instruction and the calling model generates the list,
  then persists it via `save_grocery_list`. This is an intentional
  LLM-delegation pattern, not a stub to be "fixed" into an API call.
- **No `from __future__ import annotations` anywhere in the package** — PEP
  563 stringized annotations break the MCP SDK's signature inspection for
  `@mcp.tool()` schema generation; kept consistent across all five modules.

## Tech stack

| Concern | Choice | Why |
|---|---|---|
| MCP framework | `mcp==2.0.0` (`MCPServer`) | Official SDK; decorator-registered tools; stdio transport is what Claude Desktop speaks. |
| HTTP | `httpx` (already pinned in requirements.txt) | Already a repo dep; `httpx.MockTransport` makes the Places client testable with zero new test deps. |
| Storage | `sqlite3` (stdlib) | One file (`food_concierge_data.db`), same owned-connection pattern as `observability/`; structured rows beat embeddings at this scale. |
| Config | `config/settings.py` | Single-settings-module rule; `require_google_places_key()` follows the existing `require_anthropic_api_key()` deferred-validation pattern. |
| Checkout | Deep links only | Consumer ordering APIs aren't publicly available for personal checkout; prepare-then-approve is also the right trust boundary — the agent never spends money. |

## File structure

```
food_concierge/
├── __init__.py        # package docstring + the no-future-annotations rule
├── server.py          # MCPServer + nine @mcp.tool() wrappers + error-string decorator + __main__ guard
├── places.py          # Places Text Search client, PRICE_LEVEL_* mapping, price filter (_parse_places is pure)
├── ranking.py         # deterministic weighted scoring — formula in code, not the prompt
├── store.py           # ProfileStore: preferences / order_history / grocery_lists, lock-serialized connection
└── links.py           # DoorDash/UberEats/Maps deep links + grocery prompt-back text (pure)

requirements-food.txt              # mcp==2.0.0, kept out of the base install
config/settings.py                 # + FOOD_CONCIERGE_DB_PATH, GOOGLE_PLACES_KEY, require_google_places_key()
tests/test_food_concierge.py       # 21 tests: ranking math, Places parsing + MockTransport HTTP,
                                   #   store round-trips + concurrency, link encoding
```

## Sequencing

Built in dependency order, tests alongside each step (no separate ticket
graph — this doc is the paper trail):

1. `requirements-food.txt` + verify the SDK's real import path (found the
   FastMCP→MCPServer rename here).
2. `config/settings.py`, `.env.example`, `.gitignore`/`.dockerignore` entries.
3. Pure modules `ranking.py`, `links.py` + tests.
4. `store.py` + tests (including a 4-thread concurrent-write hammer).
5. `places.py` + tests (`httpx.MockTransport`, no live API calls).
6. `server.py` wiring, then a JSON-RPC stdio smoke test: initialize →
   tools/list (all nine present) → `prepare_order_links` call succeeds →
   `search_restaurants` without a key returns the actionable error string.

## Not covered here

- Live Places API verification — no API key in the build environment; the
  mocked-HTTP tests plus first real use from Claude Desktop cover it.
- Real checkout automation, geocoded radius filtering, multi-user profiles,
  vector/semantic recall — all deliberate Phase 5+ items in the source guide,
  to be added only when a real limitation bites.
