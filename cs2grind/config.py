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
from .look import DEFAULT_LOOK, full
from .missions import DEFAULT_POOL
from .sounds import DEFAULTS as SOUNDS

FARM_MAPS = ["stattrak", "stattrack", "stat_track", "farm", "achiev", "boost", "idle", "afk", "autokill"]
VERSION = 6

DEFAULTS: dict[str, Any] = {
    "version": VERSION,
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
        "side_modes": {"deathmatch": 1, "workshop": 0.1, "other": 0},
        "dm_weapons": {**{name: 0 for name in WEAPONS}, "deagle": 0.5},  # сверх обычной платы за убийство в DM
        "dm_headshot": 50,  # на сколько процентов хедшот в DM дороже обычного убийства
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
    # Прокачка оружия: убийства на первый и на десятый уровень. worth: за сколько считается убийство в каждом режиме.
    "forge": {"first_kills": 100, "last_kills": 1500, "step": 0.1, "popular_factor": 2, "worth": {"match": 1, "deathmatch": 0.1, "workshop": 0.01}},
    "crystals": {"rate": 1000},  # сколько кредитов стоит один кристалл
    # Уровень игрока. first и last — опыт на первый и на последний уровень; 500 — это 50 убийств в матчах.
    "levels": {
        "enabled": True, "xp": {"match": 10, "deathmatch": 1, "workshop": 0.1}, "mvp": 50, "first": 500, "last": 50000,
        "reward": 50, "reward_step": 10,  # кредиты за уровень: reward + reward_step * уровень
        "card_every": 5, "boost": 10,  # boost: % ко всему заработку в игре за каждые 10 уровней
        "show_round": True, "show_tab": True, "seconds": 5, "size": 100, "x": 0.5, "y": 0.93,
    },
    "missions": {"enabled": True, "drop_chance": 35, "pool": DEFAULT_POOL},
    "antifarm": {
        "enabled": True, "ban_minutes": 5, "kills_per_second": 8,
        "map_kills": 4000, "map_minutes": 10,  # набралось и то и другое — считаем только после перезахода на карту
        "maps": FARM_MAPS,  # части названий карт, на которых ничего не считается
    },
    # Дневная цель на одной тренировочной карте. maps: имя карты или её номер в мастерской.
    "daily": {
        "enabled": True, "maps": ["training", "3604696412"], "goal": 1000, "factor": 2.0, "boost": 1.5,
        "cases": [{"name": "Орёл или решка", "chance": 40}, {"name": "Полевой запас", "chance": 40}, {"name": "Всё или ничего", "chance": 20}],
    },
    "casino": {"min_stake": 10, "daily_bonus": 100, "upgrade_margin": 5, "mines_margin": 5, "big_win": 5},
    "overlay": {
        "position": "top-left", "x": 40, "y": 40, "scale": 1.0, "opacity": 0.95,
        "sound": True, "volume": 0.6, "click_through": True,
        "popups": True, "popup_position": "top-center", "popup_seconds": 5, "popup_scale": 1.0,
        "margin": 24, "only_game": True,
    },
    "sounds": SOUNDS,
    "profile": {"ranked": "competitive"},  # чем считать матчи, которые игра называет competitive
    "look": DEFAULT_LOOK,  # описание каждого параметра в look.py
    "looks": [],  # сохранённые интерфейсы: {"name": ..., "look": {...}}
    "hotkeys": {"toggle_overlay": "F9", "settings": "F8", "click_through": "F7", "upgrade": "F6", "wheel": "F11", "bet": "Insert",
                "ally_down": "Home", "enemy_down": "End", "counter": "Page_Up", "next_scene": "Page_Down"},
    # Апгрейд по клавише прямо в игре. Место общее с бесплатным прокрутом; x и y — если перетащили.
    "quick": {"stake_mode": "fixed", "stake": 100, "percent": 10, "factor": 2.0, "seconds": 5, "place": "right", "size": 22, "x": 1.0, "y": 0.62},
    # Экран поверх игры: ниже частота и меньше эффектов — больше FPS в CS2.
    "stage": {"smooth": True, "confetti": True, "light": False, "finish": "smooth"},
    "bet": {"stake": 50, "max_stake": 500, "margin": 20, "max_coef": 3.0, "match_profit": 1000},
    # Шанс победы в матче после раунда. seconds: 0 — виден всегда; x и y — доли свободного места, если блок перетащили.
    "chance": {"enabled": True, "start": 50, "reset": True, "seconds": 8, "place": "top-center", "x": 0.5, "y": 0.13, "size": 100},
    "bonus": {
        "enabled": True, "per_match": 3, "margin": 20, "seconds": 5,
        "ace": 100, "clutch_2": 40, "clutch_3": 80, "clutch_4": 160, "clutch_5": 300,
    },
    "fun": {
        "mode": "classic", "equal": False, "spin_from": 8, "spin_to": 12, "auto_next": True, "pause": 3, "race_goal": 3,
        "remove_winner": False, "timer_minutes": 10, "extend_below": 30, "extend_seconds": 60, "spin_on_end": False,
        "panel": False, "panel_place": "right", "panel_lots": 5, "panel_x": 1.0, "panel_y": 0.24,
        # Колесо поверх игры: справа сверху, над таблицей. x и y — доли свободного места, если перетащили.
        "place": "top-right", "size": 22, "skin": "rarity", "shape": "full", "names": True, "opacity": 1.0, "linger": 5, "x": 1.0, "y": 0.0,
    },
}


OLD_ACCENTS = {"amber": "#ffb224", "ice": "#6fd0ff", "lime": "#b6ea4a", "rose": "#ff7f9f", "white": "#f2f1ec"}


class ConfigError(Exception):
    pass


def _migrate(data: dict) -> dict:
    """Переносит ключи первой версии, чтобы старый config.json продолжал работать."""
    data = copy.deepcopy(data)
    economy, achievements = data.get("economy", {}), data.get("achievements", {})
    for old, new in (("knife", "knife"), ("zeus", "taser")):
        if old in economy:
            economy.setdefault("weapons", {}).setdefault(new, economy.pop(old))
    side = economy.get("side_modes", {})
    if "version" not in data and side.get("workshop") == 0:  # раньше мастерская не оплачивалась
        side["workshop"] = DEFAULTS["economy"]["side_modes"]["workshop"]
    farm = data.get("antifarm", {})
    farm.pop("kills_per_half_minute", None)
    if data.get("version", 0) < 3 and farm.get("kills_per_second") == 6:  # прежний порог ловил обычную тренировку
        farm["kills_per_second"] = DEFAULTS["antifarm"]["kills_per_second"]
    keys = data.get("hotkeys", {})
    for name, key in DEFAULTS["hotkeys"].items():
        if name not in keys and any(str(own).lower() == key.lower() for own in keys.values()):
            keys[name] = ""  # клавиша новой функции уже занята, свою назначат в меню
    stage, fun = data.get("stage", {}), data.get("fun", {})
    if stage.get("finish") in ("random", "kick"):
        stage["finish"] = "smooth"
    if data.get("version", 0) < 5 and fun.get("place") == "center" and fun.get("size") == 70:  # прежнее колесо на пол-экрана
        del fun["place"], fun["size"]
    menu = data.get("look", {}).get("menu", {}) if isinstance(data.get("look"), dict) else {}
    if data.get("version", 0) < 6 and isinstance(menu, dict) and menu.get("nav") == "top":  # прежнее значение по умолчанию
        menu["nav"] = "side"
    if isinstance(menu, dict) and "bg" in menu:  # раньше фон был одного цвета
        menu.setdefault("bg2", menu["bg"])
    rarity = achievements.pop("rarity_rewards", None)
    if isinstance(rarity, dict):
        rewards = achievements.setdefault("rewards", {})
        for item in RARE:
            if item.rarity in rarity:
                rewards.setdefault(item.id, rarity[item.rarity])
    overlay = data.get("overlay", {})
    accent, show = overlay.pop("accent", None), overlay.pop("show", None)
    if "look" not in data and (accent or show):
        hud = {}
        if accent in OLD_ACCENTS:
            hud["accent"] = OLD_ACCENTS[accent]
        if isinstance(show, dict):
            hud["blocks"] = [b for b in DEFAULT_LOOK["hud"]["blocks"] if show.get(b, True)]
        data["look"] = {"hud": hud, "menu": {k: v for k, v in hud.items() if k == "accent"}}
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
        self._data["version"] = VERSION
        self._data["look"] = full(self._data["look"])
        if path and not path.exists():
            self._save()  # чтобы файл было где править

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
            node: Any = self._data
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            self._save()

    def _save(self) -> None:
        if self.path:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, self.path)
