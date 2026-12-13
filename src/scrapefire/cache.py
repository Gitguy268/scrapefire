"""SQLite cache (maxAge) and change tracking, so there is no Redis to run."""

import difflib
import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace("+00:00", "Z")


class Store:
    def __init__(self, path: str | None = None):
        path = path or os.environ.get("SCRAPEFIRE_CACHE") or str(Path.home() / ".cache/scrapefire/cache.sqlite3")
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.db.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, at REAL, doc TEXT)")
            self.db.execute("CREATE TABLE IF NOT EXISTS seen (url TEXT PRIMARY KEY, at REAL, markdown TEXT)")
            self.db.commit()

    def get(self, key: str, max_age_ms: int):
        if max_age_ms <= 0:
            return None
        with self.lock:
            row = self.db.execute("SELECT at, doc FROM cache WHERE key = ?", (key,)).fetchone()
        if not row or (time.time() - row[0]) * 1000 > max_age_ms:
            return None
        doc = json.loads(row[1])
        doc["metadata"].update(cacheState="hit", cachedAt=_iso(row[0]))
        return doc

    def put(self, key: str, doc: dict):
        with self.lock:
            self.db.execute("REPLACE INTO cache VALUES (?, ?, ?)", (key, time.time(), json.dumps(doc)))
            self.db.commit()

    def track(self, url: str, markdown: str, diff: bool = True) -> dict:
        """Compare with the last time this URL was scraped, then remember this version."""
        with self.lock:
            row = self.db.execute("SELECT at, markdown FROM seen WHERE url = ?", (url,)).fetchone()
            self.db.execute("REPLACE INTO seen VALUES (?, ?, ?)", (url, time.time(), markdown))
            self.db.commit()
        if row is None:
            return {"previousScrapeAt": None, "changeStatus": "new", "visibility": "visible"}
        out = {
            "previousScrapeAt": _iso(row[0]),
            "changeStatus": "same" if row[1] == markdown else "changed",
            "visibility": "visible",
        }
        if diff and out["changeStatus"] == "changed":
            lines = difflib.unified_diff(row[1].splitlines(), markdown.splitlines(), "previous", "current", lineterm="")
            out["diff"] = {"text": "\n".join(lines)}
        return out
