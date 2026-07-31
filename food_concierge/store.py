"""User profile store: preferences, order history, grocery lists. SQLite-backed.

Same owned-connection pattern as observability/metrics_collector.py. Structured
rows beat embeddings until there are hundreds of free-text memories — no vector
store here by design.
"""

import json
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS preferences (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS order_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    restaurant TEXT NOT NULL,
    item TEXT NOT NULL,
    price REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_order_history_ts ON order_history(ts);

CREATE TABLE IF NOT EXISTS grocery_lists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    list_json TEXT NOT NULL
);
"""


class ProfileStore:
    """Owns one SQLite connection, serialized by a lock.

    The MCP SDK runs sync tools in anyio worker threads, so unlike
    MetricsCollector (single-threaded FastAPI middleware) this connection can
    be hit concurrently — every public method holds the lock for its cursor
    work and commit.
    """

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def save_preference(self, key: str, value: str) -> None:
        with self._lock, closing(self._conn.cursor()) as cur:
            cur.execute(
                "INSERT OR REPLACE INTO preferences (key, value, updated_at) VALUES (?, ?, ?)",
                (key, value, time.time()),
            )
            self._conn.commit()

    def get_profile(self) -> dict:
        with self._lock, closing(self._conn.cursor()) as cur:
            cur.execute("SELECT key, value FROM preferences ORDER BY key")
            prefs = dict(cur.fetchall())
            cur.execute(
                "SELECT ts, restaurant, item, price FROM order_history ORDER BY ts DESC LIMIT 5"
            )
            orders = [
                {"ts": ts, "restaurant": restaurant, "item": item, "price": price}
                for ts, restaurant, item, price in cur.fetchall()
            ]
        return {"preferences": prefs, "recent_orders": orders}

    def log_order(self, restaurant: str, item: str, price: float) -> None:
        with self._lock, closing(self._conn.cursor()) as cur:
            cur.execute(
                "INSERT INTO order_history (ts, restaurant, item, price) VALUES (?, ?, ?, ?)",
                (time.time(), restaurant, item, price),
            )
            self._conn.commit()

    def save_grocery_list(self, list_json: str) -> int:
        """Persist a grocery list (must be valid JSON); returns the new row id."""
        json.loads(list_json)  # raises json.JSONDecodeError on garbage before we store it
        with self._lock, closing(self._conn.cursor()) as cur:
            cur.execute(
                "INSERT INTO grocery_lists (ts, list_json) VALUES (?, ?)",
                (time.time(), list_json),
            )
            self._conn.commit()
            return cur.lastrowid

    def get_grocery_lists(self, limit: int = 10) -> list[dict]:
        with self._lock, closing(self._conn.cursor()) as cur:
            cur.execute(
                "SELECT id, ts, list_json FROM grocery_lists ORDER BY ts DESC, id DESC LIMIT ?",
                (limit,),
            )
            rows = cur.fetchall()
        return [{"id": row_id, "ts": ts, "items": json.loads(raw)} for row_id, ts, raw in rows]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
