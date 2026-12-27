"""SQLite storage: settings, TMDB cache, and the user's per-file decisions."""
import json
import sqlite3
import threading
import time
from pathlib import Path

# TMDB's terms do not allow caching data for longer than six months.
CACHE_TTL = 180 * 24 * 3600

DEFAULTS = {"language": "en", "folder_language": "en", "recursive": True,
            "min_confidence": 75, "folders": []}


class Database:
    def __init__(self, path: Path | str):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        with self._lock, self._db:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS decisions (path TEXT PRIMARY KEY, ignored INTEGER NOT NULL DEFAULT 0,
                    movie_id INTEGER);
            """)
            self._db.execute("DELETE FROM cache WHERE created < ?", (time.time() - CACHE_TTL,))

    def _run(self, sql: str, args: tuple = ()) -> list:
        with self._lock, self._db:
            return self._db.execute(sql, args).fetchall()

    def get_setting(self, key: str):
        rows = self._run("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(rows[0][0]) if rows else DEFAULTS.get(key)

    def set_setting(self, key: str, value) -> None:
        self._run("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value)))

    def cache_get(self, key: str):
        rows = self._run("SELECT value, created FROM cache WHERE key=?", (key,))
        if rows and time.time() - rows[0][1] < CACHE_TTL:
            return json.loads(rows[0][0])
        return None

    def cache_put(self, key: str, value) -> None:
        self._run("INSERT OR REPLACE INTO cache VALUES (?,?,?)",
                  (key, json.dumps(value, ensure_ascii=False), time.time()))

    def cache_count(self) -> int:
        return self._run("SELECT COUNT(*) FROM cache")[0][0]

    def clear_cache(self) -> None:
        self._run("DELETE FROM cache")

    def decision(self, path: str) -> tuple[bool, int | None]:
        rows = self._run("SELECT ignored, movie_id FROM decisions WHERE path=?", (path,))
        return (bool(rows[0][0]), rows[0][1]) if rows else (False, None)

    def set_ignored(self, path: str, ignored: bool) -> None:
        self._run("INSERT INTO decisions(path, ignored) VALUES (?,?) "
                  "ON CONFLICT(path) DO UPDATE SET ignored=excluded.ignored", (path, int(ignored)))

    def set_match(self, path: str, movie_id: int) -> None:
        self._run("INSERT INTO decisions(path, movie_id) VALUES (?,?) "
                  "ON CONFLICT(path) DO UPDATE SET movie_id=excluded.movie_id, ignored=0", (path, movie_id))

    def move_decision(self, old: str, new: str) -> None:
        self._run("UPDATE OR REPLACE decisions SET path=? WHERE path=?", (new, old))

    def close(self) -> None:
        self._db.close()
