"""Central paths and constants for Fable 5 OS."""

import os
from pathlib import Path

try:
    from dotenv import load_dotenv  # type: ignore

    load_dotenv()
except ImportError:
    pass  # python-dotenv is optional in prod, where real env vars are already set

REPO_ROOT = Path(__file__).resolve().parent.parent

VAULT_DIR = REPO_ROOT / "vault"
SKILLS_DIR = REPO_ROOT / "skills"
MANIFEST_PATH = REPO_ROOT / "skills_manifest.json"
VOICE_PATTERNS_PATH = REPO_ROOT / "config" / "voice_patterns.json"

# Conservative token budget per active-skill context package (see core/context_budget.py).
CONTEXT_TOKEN_BUDGET = 8000

# Observability (see observability/) — SQLite store for metrics, incidents,
# health history, and the version audit log.
OBSERVABILITY_DB_PATH = Path(
    os.environ.get("OBSERVABILITY_DB_PATH", str(REPO_ROOT / "observability_data.db"))
)
METRICS_RETENTION_DAYS = int(os.environ.get("METRICS_RETENTION_DAYS", "30"))
DRIFT_SIGMA_THRESHOLD = float(os.environ.get("DRIFT_SIGMA_THRESHOLD", "2.0"))
REPAIR_CONSECUTIVE_THRESHOLD = int(os.environ.get("REPAIR_CONSECUTIVE_THRESHOLD", "3"))

# Read at import time so failures surface immediately in logs, but never raised
# here: nothing in Phase 1/2 calls the Anthropic API yet, so a missing key
# shouldn't break app startup. Callers that actually need it call
# require_anthropic_api_key() instead, which raises loudly at the point of use.
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
FABLE5_MODEL = os.environ.get("FABLE5_MODEL", "claude-sonnet-5")


# Food Concierge (see food_concierge/) — MCP server that runs as its own stdio
# process launched by Claude Desktop, not part of the FastAPI app.
FOOD_CONCIERGE_DB_PATH = Path(
    os.environ.get("FOOD_CONCIERGE_DB_PATH", str(REPO_ROOT / "food_concierge_data.db"))
)

# Same deferred-validation pattern as ANTHROPIC_API_KEY below: read at import,
# raised only at the point of use (search_restaurants); every other concierge
# tool works without it.
GOOGLE_PLACES_KEY = os.environ.get("GOOGLE_PLACES_KEY")


def require_google_places_key() -> str:
    """Raise a clear, actionable error if GOOGLE_PLACES_KEY isn't set.

    Call this from whichever code path first actually needs the Google Places
    API, rather than assuming GOOGLE_PLACES_KEY is present.
    """
    if not GOOGLE_PLACES_KEY:
        raise RuntimeError(
            "GOOGLE_PLACES_KEY is not set. Copy .env.example to .env and fill "
            "it in, or export GOOGLE_PLACES_KEY in your environment (Claude "
            "Desktop users: set it in the server's \"env\" block in "
            "claude_desktop_config.json)."
        )
    return GOOGLE_PLACES_KEY


def require_anthropic_api_key() -> str:
    """Raise a clear, actionable error if ANTHROPIC_API_KEY isn't set.

    Call this from whichever code path first actually needs to call the
    Anthropic API, rather than assuming ANTHROPIC_API_KEY is present.
    """
    if not ANTHROPIC_API_KEY:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and fill "
            "it in, or export ANTHROPIC_API_KEY in your environment."
        )
    return ANTHROPIC_API_KEY
