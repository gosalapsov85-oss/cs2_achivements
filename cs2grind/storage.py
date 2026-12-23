"""SQLite: баланс, статистика за всё время, достижения и история начислений."""
from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS stats (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS achievements (
    id TEXT NOT NULL, tier INTEGER NOT NULL, unlocked_at REAL NOT NULL, PRIMARY KEY (id, tier)
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, amount INTEGER NOT NULL,
    reason TEXT NOT NULL, balance INTEGER NOT NULL
);
"""


class Store:
    """Пишет только поток движка, читают и потоки Flask. Всё под одним замком."""

    def __init__(self, path: Path | str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.executescript(SCHEMA)

    @contextmanager
    def transaction(self):
        """Награда, статистика и отметка о достижении сохраняются вместе или никак."""
        with self.lock, self._db:
            yield

    def close(self) -> None:
        with self.lock:
            self._db.close()

    def stat(self, key: str) -> int:
        with self.lock:
            row = self._db.execute("SELECT value FROM stats WHERE key = ?", (key,)).fetchone()
        return row[0] if row else 0

    def stats(self) -> dict[str, int]:
        with self.lock:
            return dict(self._db.execute("SELECT key, value FROM stats"))

    def add_stat(self, key: str, amount: int = 1) -> int:
        self._db.execute(
            "INSERT INTO stats VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = value + excluded.value",
            (key, amount),
        )
        return self.stat(key)

    def raise_stat(self, key: str, value: int) -> None:
        self._db.execute(
            "INSERT INTO stats VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = MAX(value, excluded.value)",
            (key, value),
        )

    def add_credits(self, amount: int, reason: str) -> int:
        balance = self.add_stat("balance", amount)
        self._db.execute(
            "INSERT INTO history (ts, amount, reason, balance) VALUES (?, ?, ?, ?)",
            (time.time(), amount, reason, balance),
        )
        return balance

    def unlock(self, achievement: str, tier: int = 0) -> bool:
        """False, если уже получено: это и есть дедупликация."""
        cursor = self._db.execute(
            "INSERT OR IGNORE INTO achievements VALUES (?, ?, ?)", (achievement, tier, time.time())
        )
        return cursor.rowcount == 1

    def unlocked(self) -> dict[tuple[str, int], float]:
        with self.lock:
            return {(a, t): ts for a, t, ts in self._db.execute("SELECT * FROM achievements")}

    def history(self, limit: int = 100, before: int | None = None) -> list[dict]:
        with self.lock:
            rows = self._db.execute(
                "SELECT id, ts, amount, reason, balance FROM history WHERE id < ? ORDER BY id DESC LIMIT ?",
                (before or 2**62, limit),
            ).fetchall()
        return [dict(zip(("id", "ts", "amount", "reason", "balance"), row)) for row in rows]

    def reset(self) -> None:
        with self.transaction():
            for table in ("stats", "achievements", "history"):
                self._db.execute(f"DELETE FROM {table}")
