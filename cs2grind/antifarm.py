"""Защита от накрутки: карты для фарма, слишком быстрые убийства и слишком долгая сидка на одной карте.

Приложение видит только официальный GSI, поэтому судит по числу убийств и времени.
Проверяются лишь события игры: кнопки debug сюда не попадают.
"""
from __future__ import annotations

from collections import deque


def is_farm_map(name: str, words: list[str]) -> bool:
    name = name.lower()
    return any(word.lower() in name for word in words)


class KillWatch:
    """Считает убийства на текущей карте. Новый заход на карту начинает счёт заново."""

    def __init__(self) -> None:
        self.new_map()

    def new_map(self) -> None:
        self._recent: deque[float] = deque(maxlen=100)
        self._first: float | None = None
        self._kills = 0
        self.worn = False  # карта выработана: до перезахода не считаем

    def calm(self) -> None:
        """Пауза закончилась или снята: старая очередь убийств не должна включить её снова."""
        self._recent.clear()

    def too_fast(self, now: float, cfg: dict) -> bool:
        self._recent.append(now)
        return sum(now - t <= 1.0 for t in self._recent) >= cfg["kills_per_second"]

    def wear(self, now: float, cfg: dict) -> bool:
        """True ровно один раз: когда на карте набралось и убийств, и времени."""
        self._first = now if self._first is None else self._first
        self._kills += 1
        if self.worn or self._kills < cfg["map_kills"] or now - self._first < cfg["map_minutes"] * 60:
            return False
        self.worn = True
        return True
