"""SQLite: баланс, статистика, достижения, история, магазин и кейсы."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from .money import money

# Суммы пишутся с точностью до 0,1: SQLite хранит дробное число и в столбце INTEGER.
SCHEMA = """
CREATE TABLE IF NOT EXISTS stats (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS achievements (
    id TEXT NOT NULL, tier INTEGER NOT NULL, unlocked_at REAL NOT NULL, PRIMARY KEY (id, tier)
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, amount INTEGER NOT NULL,
    reason TEXT NOT NULL, balance INTEGER NOT NULL, kind TEXT NOT NULL DEFAULT 'game'
);
CREATE TABLE IF NOT EXISTS shop_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, price INTEGER NOT NULL, icon TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, name TEXT NOT NULL,
    price INTEGER NOT NULL, icon TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, icon TEXT NOT NULL,
    margin REAL NOT NULL, prizes TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, seen REAL NOT NULL, source TEXT NOT NULL,
    mode TEXT NOT NULL, map TEXT NOT NULL, kills INTEGER NOT NULL DEFAULT 0, deaths INTEGER NOT NULL DEFAULT 0,
    headshots INTEGER NOT NULL DEFAULT 0, mvps INTEGER NOT NULL DEFAULT 0, clutches INTEGER NOT NULL DEFAULT 0,
    rounds INTEGER NOT NULL DEFAULT 0, round_wins INTEGER NOT NULL DEFAULT 0, wins INTEGER NOT NULL DEFAULT 0,
    losses INTEGER NOT NULL DEFAULT 0, us INTEGER, them INTEGER, finished INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, weapon TEXT NOT NULL, finish INTEGER NOT NULL,
    rarity TEXT NOT NULL, level INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS boards (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS games (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS drops (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, source TEXT NOT NULL,
    prize TEXT NOT NULL, cost INTEGER NOT NULL, win INTEGER NOT NULL
);
"""
PROGRESS_TABLES = ("games", "stats", "achievements", "history", "purchases", "drops", "matches", "cards")
VERSION = 3
MATCH_SUMS = ("kills", "deaths", "headshots", "mvps", "clutches", "rounds", "round_wins", "wins", "losses")

STARTER_CASES = (
    ("Орёл или решка", "briefcase", 1.0, [("Орёл", 150, 50), ("Решка", 50, 50)]),
    ("Полевой запас", "ammo-box", 4.0, [
        ("Гильзы", 60, 55), ("Магазин", 180, 28), ("Ящик патронов", 400, 12),
        ("Слиток", 1200, 4), ("Бриллиант", 5000, 1),
    ]),
    ("Всё или ничего", "strongbox", 5.0, [
        ("Пыль", 20, 90), ("Пачка купюр", 1500, 8.5), ("Сейф", 8000, 1.4), ("Алмаз", 50000, 0.1),
    ]),
)


class NotEnoughCredits(Exception):
    pass


class Store:
    """Любая запись идёт внутри transaction(): замок общий для движка и потоков Flask."""

    def __init__(self, path: Path | str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.stage_until = 0.0  # место справа снизу занято апгрейдом или бесплатным прокрутом
        self._veils: list[tuple[float, float]] = []  # до какого времени и какой выигрыш не показывать
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.executescript(SCHEMA)
        self._upgrade()

    def _upgrade(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version >= VERSION:
            return
        with self.transaction():
            self._keep_old_kd()
            if version >= 2:
                self._db.execute(f"PRAGMA user_version = {VERSION}")
                return
            columns = {row[1] for row in self._db.execute("PRAGMA table_info(history)")}
            if "kind" not in columns:  # база первой версии
                self._db.execute("ALTER TABLE history ADD COLUMN kind TEXT NOT NULL DEFAULT 'game'")
            for name, icon, margin, prizes in STARTER_CASES:
                self.save_case(None, name, icon, margin, [
                    {"name": n, "value": v, "chance": c} for n, v, c in prizes
                ])
            self._db.execute(f"PRAGMA user_version = {VERSION}")

    def _keep_old_kd(self) -> None:
        """До 0.3 K/D не делился по режимам: сохраняем прежний итог отдельной строкой."""
        old = self.stats()
        if old.get("kills") or old.get("deaths"):
            values = [old.get(key, 0) for key in ("kills", "deaths", "headshots", "mvps", "clutches", "rounds", "round_wins", "match_wins", "match_losses")]
            self._db.execute(f"INSERT INTO matches (ts, seen, source, mode, map, finished, {', '.join(MATCH_SUMS)})"
                             f" VALUES (0, 0, '', 'old', '', 1, {', '.join('?' * len(values))})", values)

    # ---------- матчи для профиля ----------
    def open_match(self, source: str, map_name: str, since: float) -> int | None:
        rows = self._rows("SELECT * FROM matches ORDER BY id DESC LIMIT 1")
        same = rows and not rows[0]["finished"] and rows[0]["seen"] >= since and (rows[0]["source"], rows[0]["map"]) == (source, map_name)
        return rows[0]["id"] if same else None

    def add_match(self, now: float, source: str, mode: str, map_name: str) -> int:
        return self._db.execute("INSERT INTO matches (ts, seen, source, mode, map) VALUES (?, ?, ?, ?, ?)",
                                (now, now, source, mode, map_name)).lastrowid

    def count_match(self, match_id: int, now: float, values: dict[str, int]) -> None:
        self._db.execute(f"UPDATE matches SET seen = ?, {', '.join(f'{k} = {k} + ?' for k in values)} WHERE id = ?",
                         (now, *values.values(), match_id))

    def edit_match(self, match_id: int, **values) -> bool:
        return self._db.execute(f"UPDATE matches SET {', '.join(f'{k} = ?' for k in values)} WHERE id = ? AND mode != 'old'",
                                (*values.values(), match_id)).rowcount > 0

    def remove_match(self, match_id: int) -> None:
        self._db.execute("DELETE FROM matches WHERE id = ?", (match_id,))

    def match_totals(self) -> list[dict]:
        return self._rows(f"SELECT mode, COUNT(*) AS played, {', '.join(f'SUM({k}) AS {k}' for k in MATCH_SUMS)} FROM matches GROUP BY mode")

    def matches(self, limit: int) -> list[dict]:
        return self._rows("SELECT * FROM matches WHERE mode != 'old' ORDER BY id DESC LIMIT ?", (limit,))

    @contextmanager
    def transaction(self):
        """Всё внутри сохраняется вместе или никак."""
        with self.lock, self._db:
            yield

    def close(self) -> None:
        with self.lock:
            self._db.close()

    def _rows(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.lock:
            cursor = self._db.execute(sql, args)
            names = [column[0] for column in cursor.description]
            return [dict(zip(names, row)) for row in cursor]

    # ---------- статистика и кредиты ----------
    def stat(self, key: str) -> int | float:
        with self.lock:
            row = self._db.execute("SELECT value FROM stats WHERE key = ?", (key,)).fetchone()
        return row[0] if row else 0

    def stats(self) -> dict[str, int]:
        with self.lock:
            return dict(self._db.execute("SELECT key, value FROM stats"))

    def set_stat(self, key: str, value: int) -> None:
        self._db.execute("INSERT OR REPLACE INTO stats VALUES (?, ?)", (key, value))

    def add_stat(self, key: str, amount: int = 1) -> int:
        value = money(self.stat(key) + amount)
        self.set_stat(key, value)
        return value

    def raise_stat(self, key: str, value: int) -> None:
        self.set_stat(key, max(value, self.stat(key)))

    def add_credits(self, amount: float, reason: str, kind: str = "game") -> int:
        balance = self.add_stat("balance", amount)
        self._db.execute(
            "INSERT INTO history (ts, amount, reason, balance, kind) VALUES (?, ?, ?, ?, ?)",
            (time.time(), amount, reason, balance, kind),
        )
        return balance

    def spend(self, amount: float, reason: str, kind: str) -> int:
        if self.stat("balance") < amount:
            raise NotEnoughCredits
        return self.add_credits(-amount, reason, kind)

    def spent(self, kind: str) -> int | float:
        return money(-self._rows("SELECT COALESCE(SUM(amount), 0) AS total FROM history WHERE kind = ?", (kind,))[0]["total"])

    def earned(self) -> int:
        """Заработано в игре: выигрыши кейсов сюда не входят."""
        with self.lock:
            return money(self._db.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM history WHERE kind = 'game'"
            ).fetchone()[0])

    def history(self, limit: int = 100, before: int | None = None) -> list[dict]:
        return self._rows("SELECT * FROM history WHERE id < ? ORDER BY id DESC LIMIT ?", (before or 2**62, limit))

    # ---------- карточки за уровни ----------
    def add_card(self, now: float, weapon: str, finish: int, rarity: str, level: int) -> None:
        self._db.execute("INSERT INTO cards (ts, weapon, finish, rarity, level) VALUES (?, ?, ?, ?, ?)", (now, weapon, finish, rarity, level))

    def cards(self) -> list[dict]:
        return self._rows("SELECT * FROM cards ORDER BY id DESC")

    # ---------- достижения ----------
    def unlock(self, achievement: str, tier: int = 0) -> bool:
        """False, если уже получено: это и есть дедупликация."""
        cursor = self._db.execute(
            "INSERT OR IGNORE INTO achievements VALUES (?, ?, ?)", (achievement, tier, time.time())
        )
        return cursor.rowcount == 1

    def unlocked(self) -> dict[tuple[str, int], float]:
        with self.lock:
            return {(a, t): ts for a, t, ts in self._db.execute("SELECT * FROM achievements")}

    # ---------- магазин ----------
    def shop_items(self) -> list[dict]:
        return self._rows("SELECT * FROM shop_items ORDER BY price, id")

    def shop_item(self, item_id: int) -> dict | None:
        return next(iter(self._rows("SELECT * FROM shop_items WHERE id = ?", (item_id,))), None)

    def add_shop_item(self, name: str, price: float, icon: str) -> None:
        self._db.execute("INSERT INTO shop_items (name, price, icon) VALUES (?, ?, ?)", (name, price, icon))

    def delete_shop_item(self, item_id: int) -> bool:
        return self._db.execute("DELETE FROM shop_items WHERE id = ?", (item_id,)).rowcount == 1

    def add_purchase(self, item: dict) -> None:
        self._db.execute(
            "INSERT INTO purchases (ts, name, price, icon) VALUES (?, ?, ?, ?)",
            (time.time(), item["name"], item["price"], item["icon"]),
        )

    def purchases(self, limit: int = 100) -> list[dict]:
        return self._rows("SELECT * FROM purchases ORDER BY id DESC LIMIT ?", (limit,))

    # ---------- кейсы ----------
    def cases(self) -> list[dict]:
        rows = self._rows("SELECT * FROM cases ORDER BY id")
        return [{**row, "prizes": json.loads(row["prizes"])} for row in rows]

    def case(self, case_id: int) -> dict | None:
        return next((c for c in self.cases() if c["id"] == case_id), None)

    def save_case(self, case_id: int | None, name: str, icon: str, margin: float, prizes: list[dict]) -> bool:
        values = (name, icon, margin, json.dumps(prizes, ensure_ascii=False))
        if case_id is None:
            self._db.execute("INSERT INTO cases (name, icon, margin, prizes) VALUES (?, ?, ?, ?)", values)
            return True
        return self._db.execute(
            "UPDATE cases SET name = ?, icon = ?, margin = ?, prizes = ? WHERE id = ?", (*values, case_id)
        ).rowcount == 1

    def delete_case(self, case_id: int) -> bool:
        return self._db.execute("DELETE FROM cases WHERE id = ?", (case_id,)).rowcount == 1

    def add_drop(self, source: str, prize: str, cost: float, win: float) -> None:
        self._db.execute(
            "INSERT INTO drops (ts, source, prize, cost, win) VALUES (?, ?, ?, ?, ?)",
            (time.time(), source, prize, cost, win),
        )

    def game(self, key: str) -> dict | None:
        """Незаконченная партия: переживает закрытие меню и перезапуск."""
        row = next(iter(self._rows("SELECT data FROM games WHERE id = ?", (key,))), None)
        return json.loads(row["data"]) if row else None

    def save_game(self, key: str, data: dict | None) -> None:
        if data is None:
            self._db.execute("DELETE FROM games WHERE id = ?", (key,))
        else:
            self._db.execute("INSERT OR REPLACE INTO games VALUES (?, ?)", (key, json.dumps(data)))

    def board(self, key: str) -> dict | None:
        """Лоты аукциона: не прогресс, при сбросе остаются."""
        row = next(iter(self._rows("SELECT data FROM boards WHERE id = ?", (key,))), None)
        return json.loads(row["data"]) if row else None

    def save_board(self, key: str, data: dict) -> None:
        self._db.execute("INSERT OR REPLACE INTO boards VALUES (?, ?)", (key, json.dumps(data, ensure_ascii=False)))

    def veil(self, amount: float, seconds: float) -> None:
        """Выигрыш уже зачислен, но до конца прокрутки баланс его не выдаёт."""
        with self.lock:
            now = time.time()
            self._veils = [*(v for v in self._veils if v[0] > now), (now + seconds, amount)]

    def shown_balance(self) -> int | float:
        with self.lock:
            hidden = sum(amount for until, amount in self._veils if time.time() < until)
            return money(max(0, self.stat("balance") - hidden))

    def drops(self, limit: int = 20) -> list[dict]:
        return self._rows("SELECT * FROM drops ORDER BY id DESC LIMIT ?", (limit,))

    def drop_totals(self) -> dict:
        row = self._rows(
            "SELECT COUNT(*) AS count, COALESCE(SUM(cost), 0) AS spent, COALESCE(SUM(win), 0) AS won,"
            " COALESCE(MAX(win), 0) AS best FROM drops"
        )[0]
        return {key: money(value) for key, value in row.items()}

    def reset(self) -> None:
        """Стирает прогресс. Товары и кейсы — это настройка, они остаются."""
        with self.transaction():
            for table in PROGRESS_TABLES:
                self._db.execute(f"DELETE FROM {table}")
