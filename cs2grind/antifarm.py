"""Защита от накрутки: карты для фарма и слишком подозрительные серии убийств.

Приложение видит только официальный GSI, поэтому судит по числу и ритму убийств.
Проверяются лишь события игры: кнопки debug сюда не попадают.
"""
from __future__ import annotations

from collections import deque

HALF_MINUTE = 30.0
MACRO_KILLS = 12        # столько убийств подряд с одинаковым шагом живой игрок не делает
MACRO_SPREAD = 0.25     # секунды; GSI и сам неровный, меньше ставить нельзя
MACRO_MIN_STEP = 0.8


def is_farm_map(name: str, words: list[str]) -> bool:
    name = name.lower()
    return any(word.lower() in name for word in words)


class KillWatch:
    def __init__(self) -> None:
        self._times: deque[float] = deque(maxlen=200)

    def clear(self) -> None:
        self._times.clear()

    def check(self, now: float, cfg: dict, round_kills: int, enemies: int) -> str | None:
        """Возвращает причину, если очередное убийство похоже на накрутку."""
        times = self._times
        times.append(now)
        if sum(now - t <= 1.0 for t in times) >= cfg["kills_per_second"]:
            return "Слишком много убийств за секунду"
        if sum(now - t <= HALF_MINUTE for t in times) >= cfg["kills_per_half_minute"]:
            return "Слишком много убийств за полминуты"
        if enemies and round_kills > enemies:
            return "За раунд убито больше врагов, чем есть в команде"
        if len(times) >= MACRO_KILLS:
            last = list(times)[-MACRO_KILLS:]
            steps = [b - a for a, b in zip(last, last[1:])]
            if min(steps) >= MACRO_MIN_STEP and max(steps) - min(steps) < MACRO_SPREAD:
                return "Убийства идут через одинаковые промежутки, как у макроса"
        return None
