"""config.json: чтение, значения по умолчанию, потокобезопасное атомарное сохранение."""
from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "server": {"host": "127.0.0.1", "port": 3000},
    "gsi": {"auth_token": ""},
    "log": {"path": "", "poll_ms": 100},
    "tracking": {
        "count_warmup": False,
        "kill_merge_ms": 600,
        "round_modes": ["competitive", "casual", "scrimcomp2v2", "scrimcomp5v5", "custom"],
        "team_size": {"competitive": 5, "scrimcomp2v2": 2, "scrimcomp5v5": 5, "casual": 10, "default": 5},
        "blind_threshold": 60,
        "smoke_threshold": 60,
        "clutch_fallback": True,
        "clutch_fallback_min_kills": 3,
        "clutch_fallback_window_sec": 40,
    },
    "economy": {
        "kill": 10, "headshot": 5, "knife": 100, "zeus": 50,
        "multikill": {"2": 30, "3": 75, "4": 150, "5": 400},
        "multikill_mode": "upgrade",
        "round_win": 40, "match_win": 150, "mvp": 25,
        "clutch": {"2": 100, "3": 200, "4": 400, "5": 800},
        "plant": 20, "defuse": 30, "ninja_defuse": 150,
    },
    "achievements": {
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
        "rarity_rewards": {"common": 100, "rare": 500, "epic": 1000, "legendary": 2500, "mythic": 5000},
        "brink_hp": 10,
        "eco_money": 2000,
    },
    "overlay": {
        "position": "top-left", "x": 40, "y": 40, "scale": 1.0, "opacity": 0.92, "volume": 0.6,
        "click_through": True, "popups": True, "popup_position": "top-center", "popup_seconds": 5,
    },
    "hotkeys": {"toggle_overlay": "F9", "settings": "F8", "click_through": "F7"},
}


class ConfigError(Exception):
    pass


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
        self._data = _merge(DEFAULTS, loaded)

    def section(self, name: str) -> dict:
        with self._lock:
            return copy.deepcopy(self._data[name])

    def update(self, section: str, *, save: bool = True, **values: Any) -> None:
        with self._lock:
            self._data[section].update(values)
            if not self.path or not save:
                return
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, self.path)
