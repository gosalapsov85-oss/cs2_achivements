"""Шанс победы в матче: стартовый процент и счёт. На ставки и кредиты не влияет."""
from __future__ import annotations

from functools import lru_cache
from typing import Any, Callable

from .config import Config
from .events import Fact, MatchLoss, MatchWin

EVEN = 50
OVERTIME = 3  # овертайм: по три раунда за сторону, победа с четвёртого


def _race(p: float, us: int, them: int, goal: int, draw: float) -> float:
    """Кто первым возьмёт goal раундов. draw — чего стоит счёт goal-1 : goal-1."""
    @lru_cache(None)
    def step(a: int, b: int) -> float:
        if a >= goal or b >= goal:
            return float(a > b)
        if a == b == goal - 1:
            return draw
        return p * step(a + 1, b) + (1 - p) * step(a, b + 1)
    return step(us, them)


def _from_score(p: float, us: int, them: int, goal: int) -> float:
    lost = _race(1 - p, 0, 0, OVERTIME + 1, 0.0)
    won = _race(p, 0, 0, OVERTIME + 1, 0.0)
    extra = won / (won + lost)  # овертаймы играют, пока кто-то не выиграет
    level = goal - 1
    if min(us, them) < level:
        return _race(p, us, them, goal, extra)
    level += (min(us, them) - level) // OVERTIME * OVERTIME
    return _race(p, us - level, them - level, OVERTIME + 1, extra)


@lru_cache(maxsize=256)
def _per_round(start: float, goal: int) -> float:
    """Какой шанс раунда даёт такой шанс матча при 0:0."""
    low, high = 0.0, 1.0
    for _ in range(40):
        middle = (low + high) / 2
        if _from_score(middle, 0, 0, goal) < start:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def match_chance(us: int, them: int, start: float = 0.5, goal: int = 13) -> float:
    return _from_score(_per_round(start, goal), us, them, goal)


def percent(chance: float) -> int:
    """0 и 100 — только когда матч уже решён."""
    return round(chance * 100) if chance in (0.0, 1.0) else min(99, max(1, round(chance * 100)))


class MatchChance:
    def __init__(self, config: Config, publish: Callable[[dict], None]):
        self._config, self._publish = config, publish
        self._now: dict | None = None

    def view(self) -> dict:
        return {"now": self._now, "start": self._config.section("chance")["start"]}

    def look(self, match: dict | None) -> None:
        """Вызывается после каждого пакета GSI, говорит только об изменениях."""
        old = self._now
        if not match:
            if old:
                self._set(None)
            return
        us, them, goal = match["us"], match["them"], match["goal"]
        start = self._config.section("chance")["start"]
        fresh = {"us": us, "them": them, "map": match["map"], "start": start, "before": None, "won": None,
                 "chance": percent(match_chance(us, them, start / 100, goal))}
        if not old or old["map"] != match["map"] or us + them < old["us"] + old["them"]:
            self._set(fresh)  # новый матч или приложение включили посреди игры
        elif us + them == old["us"] + old["them"]:
            # Те же раунды в другом порядке — смена сторон: счёт уже поменялся местами, а команда игрока ещё нет.
            if us == old["us"] and start != old["start"]:
                self._set(fresh)
        elif (us - old["us"], them - old["them"]) in ((1, 0), (0, 1)):
            self._set({**fresh, "before": old["chance"], "won": us > old["us"]})
        else:
            self._set(fresh)  # часть раундов прошла без нас

    def on_fact(self, fact: Fact) -> None:
        cfg = self._config.section("chance")
        if isinstance(fact, (MatchWin, MatchLoss)) and cfg["reset"] and cfg["start"] != EVEN:
            self._config.set(["chance", "start"], EVEN)  # процент вписывали для этого матча
            if self._now:
                self._now = {**self._now, "start": EVEN}  # итог на экране не трогаем
            self._publish({"type": "config"})

    def _set(self, now: dict | None) -> None:
        self._now = now
        self._publish({"type": "chance", "view": now})


DEMO: dict[str, Any] = {"us": 7, "them": 5, "map": "de_mirage", "start": 50, "before": 61, "won": True, "chance": 71}
