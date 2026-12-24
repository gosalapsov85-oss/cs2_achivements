"""Какие настройки можно менять из меню и какие значения допустимы."""
from __future__ import annotations

import re
from typing import Any

from .achievements import GRIND, RARE
from .config import DEFAULTS
from .missions import METRICS, SCOPES
from .money import parse
from .sounds import ACTIONS

CORNERS = ("top-left", "top-center", "top-right", "bottom-left", "bottom-center", "bottom-right")
WHEEL = ("top-left", "top-right", "left", "center", "right", "bottom-left", "bottom-right")
CHOICES = {
    "economy.multikill_mode": ("upgrade", "cumulative"),
    "overlay.position": (*CORNERS, "custom"),
    "overlay.popup_position": CORNERS,
    "chance.place": (*CORNERS, "custom"),
    "quick.stake_mode": ("fixed", "percent", "all"),
    "quick.place": ("right", "center", "custom"),
    "profile.ranked": ("premier", "competitive"),
    "stage.finish": ("smooth", "crawl"),
    "fun.mode": ("classic", "knockout", "race", "bracket"), "fun.place": (*WHEEL, "custom"), "fun.shape": ("full", "half", "strip"),
    "fun.panel_place": ("left", "right", "custom"), "fun.skin": ("rarity", "theme", "neon"),
}
RANGES = {
    "overlay.scale": (0.6, 2.0), "overlay.opacity": (0.2, 1.0), "overlay.popup_scale": (0.6, 2.0), "overlay.margin": (0, 400), "overlay.volume": (0.0, 1.0),
    "overlay.popup_seconds": (2, 15), "missions.drop_chance": (0, 100),
    "casino.upgrade_margin": (0, 90), "casino.mines_margin": (0, 90), "casino.big_win": (2, 1000), "achievements.brink_hp": (1, 100),
    "casino.min_stake": (1, 1_000_000), "antifarm.ban_minutes": (1, 120),
    "antifarm.kills_per_second": (2, 50), "antifarm.map_kills": (10, 1_000_000), "antifarm.map_minutes": (0, 1440),
    "quick.stake": (1, 1_000_000_000), "quick.percent": (1, 100), "quick.factor": (1.1, 1000.0), "quick.seconds": (2, 20),
    "quick.size": (16, 60), "quick.x": (0.0, 1.0), "quick.y": (0.0, 1.0),
    "fun.spin_from": (1, 300), "fun.spin_to": (1, 300), "fun.pause": (0, 60), "fun.race_goal": (1, 50),
    "fun.timer_minutes": (1, 1440), "fun.extend_below": (0, 3600), "fun.extend_seconds": (0, 3600),
    "fun.panel_lots": (1, 15), "fun.size": (15, 100), "fun.linger": (1, 30), "fun.opacity": (0.2, 1.0),
    "fun.x": (0.0, 1.0), "fun.y": (0.0, 1.0), "fun.panel_x": (0.0, 1.0), "fun.panel_y": (0.0, 1.0),
    "bet.stake": (1, 1_000_000), "bet.max_stake": (1, 1_000_000), "bet.margin": (5, 90), "bet.max_coef": (1.1, 20.0),
    "chance.start": (1, 99), "chance.seconds": (0, 60), "chance.size": (60, 200), "chance.x": (0.0, 1.0), "chance.y": (0.0, 1.0),
    "forge.first_kills": (1, 1_000_000), "forge.last_kills": (1, 1_000_000), "forge.step": (0.0, 1.0), "forge.popular_factor": (1.0, 100.0), "crystals.rate": (1, 100_000_000),
    "forge.worth.match": (0.0, 100.0), "forge.worth.deathmatch": (0.0, 100.0), "forge.worth.workshop": (0.0, 100.0), "levels.boost": (0, 100),
    "levels.first": (1, 10_000_000), "levels.last": (1, 10_000_000), "levels.card_every": (0, 100), "levels.seconds": (3, 15), "levels.size": (60, 200),
    "levels.x": (0.0, 1.0), "levels.y": (0.0, 1.0),
    "daily.goal": (1, 100_000), "daily.factor": (1.0, 10.0), "daily.boost": (1.0, 10.0),
    "bet.match_profit": (0, 10_000_000), "bonus.per_match": (0, 30), "bonus.margin": (0, 90), "bonus.seconds": (3, 12),
}
EDITABLE = ("economy", "achievements", "missions", "casino", "overlay", "antifarm", "quick", "fun", "stage", "bet", "bonus", "chance", "daily", "forge", "crystals", "levels", "hotkeys", "sounds", "profile")
HOTKEY = re.compile(r"((ctrl|alt|shift)\+)*(f([1-9]|1\d|2[0-4])|insert|delete|home|end|page_up|page_down|pause|scroll_lock)", re.I)
# Здесь лежат кредиты, поэтому допустимы десятые доли.
MONEY = ("economy.", "achievements.rewards.", "achievements.tier_rewards", "casino.daily_bonus", "casino.min_stake", "quick.stake",
         "bet.stake", "bet.max_stake", "bet.match_profit", "bonus.ace", "bonus.clutch_", "levels.xp.", "levels.mvp", "levels.reward")
MAX_REWARD = 1_000_000


class SettingError(ValueError):
    pass


def _whole(value: Any, low: int, high: int, what: str = "Значение") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise SettingError(f"{what}: нужно целое число от {low} до {high}")
    return value


def _money(value: Any, low: float, high: float, what: str = "Значение") -> int | float:
    amount = parse(value, low, high)
    if amount is None:
        raise SettingError(f"{what}: нужно число от {low} до {high}, не точнее 0,1")
    return amount


def _pool(value: Any) -> list[dict]:
    if not isinstance(value, list) or len(value) > 50:
        raise SettingError("Заданий может быть не больше 50")
    out, used = [], set()
    for number, item in enumerate(value, 1):
        item = item if isinstance(item, dict) else {}
        title = str(item.get("title", "")).strip()
        if not 1 <= len(title) <= 60:
            raise SettingError(f"Задание {number}: название от 1 до 60 символов")
        if item.get("metric") not in METRICS or item.get("scope") not in SCOPES:
            raise SettingError(f"Задание {number}: неизвестное условие")
        key = str(item.get("id") or f"custom{number}")[:40]
        while key in used:
            key += "_"
        used.add(key)
        out.append({
            "id": key, "title": title, "metric": item["metric"], "scope": item["scope"],
            "target": _whole(item.get("target"), 1, 100, f"Задание {number}, цель"),
            "reward": _money(item.get("reward"), 0, MAX_REWARD, f"Задание {number}, награда"),
            "enabled": bool(item.get("enabled", True)),
        })
    return out


def validate(path: str, value: Any, hotkeys: dict[str, str] | None = None) -> tuple[list[str], Any]:
    keys = path.split(".")
    if keys[0] not in EDITABLE:
        raise SettingError("Эту настройку нельзя менять из меню")
    default: Any = DEFAULTS
    for key in keys:
        if not isinstance(default, dict) or key not in default:
            raise SettingError(f"Неизвестная настройка: {path}")
        default = default[key]

    if path == "missions.pool":
        return keys, _pool(value)
    if path == "achievements.disabled":
        known = {item.id for item in (*GRIND, *RARE)}
        if not isinstance(value, list) or not set(map(str, value)) <= known:
            raise SettingError("Неизвестное достижение")
        return keys, sorted(set(value))
    if path == "antifarm.maps":
        if not isinstance(value, list) or len(value) > 50:
            raise SettingError("Не больше 50 карт")
        words = [str(v).strip().lower()[:60] for v in value]
        if any(len(w) < 3 for w in words):  # короткий кусок совпал бы с обычными картами
            raise SettingError("Часть названия карты: не короче 3 букв")
        return keys, list(dict.fromkeys(words))
    if keys[0] == "hotkeys":
        key = "".join(str(value or "").split())
        if key and not HOTKEY.fullmatch(key):  # буквы нельзя: в русской раскладке они другие, да и мешают игре
            raise SettingError("Подойдут F1–F24, Insert, Delete, Home, End, PageUp, PageDown, Pause, можно с Ctrl, Alt или Shift")
        if key and any(name != keys[1] and other.lower() == key.lower() for name, other in (hotkeys or {}).items()):
            raise SettingError("Эта клавиша уже занята")
        return keys, key
    if path in ("daily.maps", "daily.cases"):  # правятся только в config.json
        raise SettingError("Эту настройку нельзя менять из меню")
    if keys[0] == "sounds" and len(keys) == 3 and keys[1] in ACTIONS:
        if keys[2] == "volume":
            return keys, _whole(value, 0, 200)
        if not isinstance(value, str) or len(value) > 60:  # есть ли такой звук, проверяет сервер
            raise SettingError("Неизвестный звук")
        return keys, value
    if path in CHOICES:
        if value not in CHOICES[path]:
            raise SettingError("Недопустимый вариант")
        return keys, value
    if isinstance(default, bool):
        if not isinstance(value, bool):
            raise SettingError("Нужно да или нет")
        return keys, value
    if isinstance(default, list):  # пороги и награды уровней
        if not isinstance(value, list) or len(value) != len(default):
            raise SettingError(f"Нужно {len(default)} чисел")
        check = _money if path.startswith(MONEY) else _whole
        numbers = [check(v, 0, 10_000_000) for v in value]
        if keys[-2] == "tiers" and (numbers[0] < 1 or any(a >= b for a, b in zip(numbers, numbers[1:]))):
            raise SettingError("Пороги должны расти от уровня к уровню")
        return keys, numbers
    if path == "economy.dm_headshot":
        return keys, _whole(value, 0, 1000)
    if path.startswith(MONEY):
        return keys, _money(value, *RANGES.get(path, (0, MAX_REWARD)))
    if isinstance(default, float):
        low, high = RANGES[path]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise SettingError(f"Нужно число от {low} до {high}")
        return keys, float(value)
    if isinstance(default, int):
        return keys, _whole(value, *RANGES.get(path, (0, MAX_REWARD)))
    raise SettingError("Эту настройку нельзя менять из меню")
