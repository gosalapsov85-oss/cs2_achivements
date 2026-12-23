"""config.json: чтение, значения по умолчанию, потокобезопасное атомарное сохранение."""
from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path
from typing import Any

from .achievements import RARE, RARITY_REWARDS
from .events import WEAPONS
from .missions import DEFAULT_POOL

DEFAULTS: dict[str, Any] = {
    "server": {"host": "127.0.0.1", "port": 3000},
    "gsi": {"auth_token": ""},
    "log": {"path": "", "poll_ms": 100},
    "tracking": {
        "count_warmup": False,
        "kill_merge_ms": 600,
        "round_modes": ["competitive", "casual", "scrimcomp2v2", "scrimcomp5v5"],
        "team_size": {"competitive": 5, "scrimcomp2v2": 2, "scrimcomp5v5": 5, "casual": 10, "default": 5},
        "blind_threshold": 60,
        "smoke_threshold": 60,
        "clutch_fallback": True,
        "clutch_fallback_min_kills": 3,
        "clutch_fallback_window_sec": 40,
    },
    "economy": {
        "kill": 10,
        "headshot": 5,
        "weapons": {**{name: 0 for name in WEAPONS}, "knife": 100, "taser": 50},
        "multikill": {"2": 30, "3": 75, "4": 150, "5": 400},
        "multikill_mode": "upgrade",
        "round_win": 40,
        "match_win": 150,
        "win_streak": 50,
        "mvp": 25,
        "clutch": {"2": 100, "3": 200, "4": 400, "5": 800},
        "plant": 20,
        "defuse": 30,
        "ninja_defuse": 150,
        "side_modes": {"deathmatch": 1, "workshop": 0, "other": 0},
    },
    "achievements": {
        "disabled": [],
        "tier_rewards": [100, 250, 500, 1000, 2500],
        "tiers": {
            "kills": [100, 500, 2500, 10000, 25000],
            "headshots": [50, 250, 1000, 4000, 10000],
            "match_wins": [10, 50, 150, 400, 1000],
            "aces": [1, 10, 30, 75, 150],
            "clutches": [5, 25, 100, 300, 750],
            "knife_kills": [5, 25, 100, 250, 500],
            "defuses": [10, 50, 200, 500, 1000],
            "molotov_kills": [5, 25, 75, 200, 500],
        },
        "rewards": {item.id: RARITY_REWARDS[item.rarity] for item in RARE},
        "brink_hp": 10,
        "eco_money": 2000,
    },
    "missions": {"enabled": True, "drop_chance": 35, "pool": DEFAULT_POOL},
    "casino": {"daily_bonus": 100, "upgrade_margin": 5, "big_win": 5},
    "overlay": {
        "position": "top-left", "x": 40, "y": 40, "scale": 1.0, "opacity": 0.95,
        "sound": True, "volume": 0.6, "click_through": True,
        "popups": True, "popup_position": "top-center", "popup_seconds": 5,
        "accent": "amber",
        "show": {"balance": True, "kd": True, "streak": True, "progress": True, "mission": True},
    },
    "hotkeys": {"toggle_overlay": "F9", "settings": "F8", "click_through": "F7"},
}


class ConfigError(Exception):
    pass


def _migrate(data: dict) -> dict:
    """Переносит ключи первой версии, чтобы старый config.json продолжал работать."""
    data = copy.deepcopy(data)
    economy, achievements = data.get("economy", {}), data.get("achievements", {})
    for old, new in (("knife", "knife"), ("zeus", "taser")):
        if old in economy:
            economy.setdefault("weapons", {}).setdefault(new, economy.pop(old))
    rarity = achievements.pop("rarity_rewards", None)
    if isinstance(rarity, dict):
        rewards = achievements.setdefault("rewards", {})
        for item in RARE:
            if item.rarity in rarity:
                rewards.setdefault(item.id, rarity[item.rarity])
    return data


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    def __init__(self, path: Path | None = None, data: dict | None = None):
        self.path = path
        self._lock = threading.RLock()
        loaded = data or {}
        if path and path.exists():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8-sig"))
            except json.JSONDecodeError as exc:
                # Не перезаписываем повреждённый файл: там могут быть ручные правки.
                raise ConfigError(f"Ошибка в {path.name}, строка {exc.lineno}: {exc.msg}") from exc
            if not isinstance(loaded, dict):
                raise ConfigError(f"{path.name}: ожидался JSON-объект")
        self._data = _merge(DEFAULTS, _migrate(loaded))

    def section(self, name: str) -> dict:
        with self._lock:
            return copy.deepcopy(self._data[name])

    def update(self, section: str, *, save: bool = True, **values: Any) -> None:
        with self._lock:
            self._data[section].update(values)
            if save:
                self._save()

    def set(self, path: list[str], value: Any) -> None:
        """Меняет один вложенный ключ: ["economy", "weapons", "m249"]."""
        with self._lock:
            node = self._data
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            self._save()

    def _save(self) -> None:
        if self.path:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, self.path)
