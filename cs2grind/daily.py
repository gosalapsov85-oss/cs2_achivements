"""Дневная цель на карте TRAINING.01: удвоенная плата, потом колесо с кейсами или надбавка до конца дня."""
from __future__ import annotations

import datetime as dt
import secrets
import time
from bisect import bisect_right
from itertools import accumulate
from typing import Callable

from .casino import CasinoError
from .config import Config
from .money import floor_money, money
from .motion import draw
from .storage import Store

COLORS = ("#5b7bff", "#3fc48a", "#ffb224")
TURNS = 2  # каждый кейс встречается на колесе дважды


def is_daily_map(name: str, maps: list[str]) -> bool:
    """Совпасть должна целая часть пути: у других карт слово training тоже встречается в названии."""
    parts = name.lower().replace("\\", "/").split("/")
    return any(word.lower() in parts for word in maps)


class Daily:
    def __init__(self, config: Config, store: Store, today: Callable[[], int] = lambda: dt.date.today().toordinal()):
        self._config, self._store, self._today = config, store, today

    def _state(self) -> dict:
        """Новый день обнуляет убийства и надбавку. Невыбранная награда и бесплатные кейсы остаются."""
        state = self._store.game("daily") or {"day": 0, "ready": 0, "free": []}
        if state["day"] != self._today():
            state = {"day": self._today(), "kills": 0, "done": False, "boost": False, "extra": 0,
                     "ready": state["ready"], "free": state["free"]}
        return state

    # ---------- убийства: вызывается внутри транзакции правил ----------
    def applies(self, map_name: str) -> bool:
        cfg = self._config.section("daily")
        return cfg["enabled"] and is_daily_map(map_name, cfg["maps"])

    def kill(self, per_kill: float) -> tuple[int | float, str, bool]:
        """Сколько заплатить, подпись и набрана ли цель именно сейчас."""
        cfg, state = self._config.section("daily"), self._state()
        state["kills"] += 1
        amount, reason = per_kill, "Убийство"
        if state["kills"] <= cfg["goal"]:
            amount, reason = per_kill * cfg["factor"], f"Убийство ×{cfg['factor']:g}"
        elif state["boost"]:
            # 0,1 × 1,5 меньше шага кредита, поэтому платим по накопленной сумме: 0,1, потом 0,2.
            rate, count = per_kill * cfg["boost"], state["extra"]
            amount, reason = money(floor_money(rate * (count + 1)) - floor_money(rate * count)), f"Убийство ×{cfg['boost']:g}"
            state["extra"] += 1
        reached = not state["done"] and state["kills"] >= cfg["goal"]
        if reached:
            state["done"] = True
            state["ready"] += 1
        self._store.save_game("daily", state)
        return amount, reason.replace(".", ","), reached

    # ---------- награда ----------
    def _take(self) -> dict:
        state = self._state()
        if not state["ready"]:
            raise CasinoError("Награда откроется, когда наберёте цель на день")
        state["ready"] -= 1
        return state

    def boost(self) -> None:
        with self._store.transaction():
            state = self._take()
            if state["boost"]:
                raise CasinoError("Надбавка на сегодня уже включена")
            state["boost"] = True
            self._store.save_game("daily", state)

    def sectors(self) -> list[dict]:
        cases = self._config.section("daily")["cases"]
        total = sum(case["chance"] for case in cases)
        return [{"id": i, "name": case["name"], "share": case["chance"] / total / TURNS, "color": COLORS[i % len(COLORS)]}
                for _ in range(TURNS) for i, case in enumerate(cases)]

    def spin(self) -> dict:
        with self._store.transaction():
            state, sectors = self._take(), self.sectors()
            roll = secrets.randbelow(10**9) / 10**9
            index = min(bisect_right(list(accumulate(s["share"] for s in sectors)), roll), len(sectors) - 1)
            state["free"].append(sectors[index]["name"])
            self._store.save_game("daily", state)
        return {"sectors": sectors, "index": index, "roll": roll, "turns": 5 + secrets.randbelow(1000) / 1000, "seconds": 7,
                "started": time.time(), "ease": draw("smooth"), "name": sectors[index]["name"]}

    def use_free(self, name: str) -> None:
        """Внутри транзакции открытия: кейс не спишется, если открыть его не удалось."""
        state = self._state()
        if name not in state["free"]:
            raise CasinoError("Такого бесплатного кейса нет")
        state["free"].remove(name)
        self._store.save_game("daily", state)

    def view(self) -> dict:
        with self._store.lock:
            state = self._state()
            return {**state, "sectors": self.sectors(), "settings": self._config.section("daily"),
                    "per_kill": self._config.section("economy")["side_modes"]["workshop"], "now": time.time()}
