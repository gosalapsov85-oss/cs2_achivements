"""Кредиты с точностью до 0,1. Каждый результат округляется, поэтому 0,1 + 0,2 даёт ровно 0,3."""
from __future__ import annotations

import math
from typing import Any


def money(value: float) -> int | float:
    value = round(value, 1)
    return int(value) if value == int(value) else value


def floor_money(value: float) -> int | float:
    return money(math.floor(value * 10 + 1e-6) / 10)


def parse(value: Any, low: float, high: float) -> int | float | None:
    """None, если это не число, оно вне границ или точнее 0,1."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        return None
    return money(value) if abs(value - round(value, 1)) < 1e-6 else None
