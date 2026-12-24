"""Как останавливаются колёса. Исход выбран заранее, здесь только движение.

Та же формула записана в web/wheel.js: меню, игра и OBS должны показывать один и тот же кадр.
"""
from __future__ import annotations

FINISHES = ("smooth", "crawl")  # рывка в конце нет: он выглядел как подкрутка
WINDUP = 0.07  # доля времени на разгон


def draw(choice: str) -> dict:
    return {"kind": choice if choice in FINISHES else "smooth"}


def _roll(t: float, power: float) -> float:
    """Пройденная доля пути: разгон, затем торможение по степени."""
    whole = WINDUP / 2 + (1 - WINDUP) / (power + 1)
    if t < WINDUP:
        return t * t / (2 * WINDUP) / whole
    left = (1 - t) / (1 - WINDUP)
    return (WINDUP / 2 + (1 - WINDUP) / (power + 1) * (1 - left ** (power + 1))) / whole


def travelled(t: float, turns: float, ease: dict) -> float:
    """Сколько оборотов из turns пройдено к моменту t (0..1)."""
    t = min(1.0, max(0.0, t))
    if ease["kind"] == "crawl":
        return turns * _roll(t, 4.4)
    return turns * _roll(t, 2.5)
