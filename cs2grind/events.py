"""Игровые факты. Tracker создаёт их из GSI и лога, Rules превращает в награды."""
from __future__ import annotations

from dataclasses import dataclass, field

PISTOLS = {
    "glock", "hkp2000", "usp_silencer", "usp_silencer_off", "p250", "elite", "fiveseven",
    "tec9", "cz75a", "deagle", "revolver",
}
SNIPERS = {"awp", "ssg08"}

# Всё, за что можно назначить надбавку: ключ совпадает с результатом normalize_weapon.
WEAPONS = {
    "knife": "Нож", "taser": "Zeus", "inferno": "Огонь", "hegrenade": "Осколочная граната",
    "flashbang": "Световая граната", "smokegrenade": "Дымовая граната", "decoy": "Ложная граната",
    "glock": "Glock-18", "usp_silencer": "USP-S", "hkp2000": "P2000", "p250": "P250", "elite": "Dual Berettas",
    "fiveseven": "Five-SeveN", "tec9": "Tec-9", "cz75a": "CZ75-Auto", "deagle": "Desert Eagle", "revolver": "R8",
    "mac10": "MAC-10", "mp9": "MP9", "mp7": "MP7", "mp5sd": "MP5-SD", "ump45": "UMP-45", "p90": "P90",
    "bizon": "ПП-19 Бизон", "nova": "Nova", "xm1014": "XM1014", "sawedoff": "Sawed-Off", "mag7": "MAG-7",
    "m249": "M249", "negev": "Negev", "galilar": "Galil AR", "famas": "FAMAS", "ak47": "AK-47", "m4a1": "M4A4",
    "m4a1_silencer": "M4A1-S", "aug": "AUG", "sg556": "SG 553", "ssg08": "SSG 08", "awp": "AWP",
    "g3sg1": "G3SG1", "scar20": "SCAR-20",
}


def normalize_weapon(name: str) -> str:
    """Приводит имена из GSI ("weapon_ak47") и лога ("ak47") к одному виду."""
    name = (name or "").lower().removeprefix("weapon_")
    if "knife" in name or name == "bayonet":
        return "knife"
    if name in {"molotov", "incgrenade", "firebomb", "inferno"}:
        return "inferno"
    return name.removesuffix("_off")  # снятый глушитель: то же оружие


@dataclass
class Kill:
    weapon: str = ""
    headshot: bool = False
    flags: set[str] = field(default_factory=set)  # noscope, blind, smoke, penetrated
    # True, если флаги пришли из подробной строки лога, то есть noscope можно верить.
    has_flags: bool = False
    money: int | None = None
    victim: str = ""


@dataclass
class Headshot:
    """Хедшот по уже засчитанному убийству: счётчик пришёл отдельным пакетом."""


@dataclass
class Death:
    pass


@dataclass
class RoundStart:
    # Ненулевой seed: приложение запустили посреди раунда, эти убийства уже были.
    seed_kills: int = 0
    counts_multikills: bool = True
    fresh: bool = False  # раунд действительно начался, а не подхвачен на ходу


@dataclass
class RoundEnd:
    won: bool = False
    hp: int = 0


@dataclass
class MatchWin:
    us: int = 0
    them: int = 0


@dataclass
class MatchLoss:
    us: int = 0
    them: int = 0


@dataclass
class MatchMode:
    """kind: match (полные награды), deathmatch, workshop, other, farm (не считаем) или "" (не в игре)."""
    kind: str = ""
    competitive: bool = False
    enemies: int = 0  # сколько врагов в раунде; 0 — враги возрождаются
    map: str = ""
    name: str = ""  # режим, как его назвала игра


@dataclass
class Mvp:
    pass


@dataclass
class Plant:
    pass


@dataclass
class Defuse:
    ninja: bool = False


@dataclass
class Clutch:
    versus: int = 2
    approx: bool = False  # True: приблизительное определение по GSI


Fact = Kill | Headshot | Death | RoundStart | RoundEnd | MatchWin | MatchLoss | MatchMode | Mvp | Plant | Defuse | Clutch
