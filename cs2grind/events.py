"""Игровые факты. Tracker создаёт их из GSI и лога, Rules превращает в награды."""
from __future__ import annotations

from dataclasses import dataclass, field

PISTOLS = {
    "glock", "hkp2000", "usp_silencer", "usp_silencer_off", "p250", "elite", "fiveseven",
    "tec9", "cz75a", "deagle", "revolver",
}
SNIPERS = {"awp", "ssg08"}


def normalize_weapon(name: str) -> str:
    """Приводит имена из GSI ("weapon_ak47") и лога ("ak47") к одному виду."""
    name = (name or "").lower().removeprefix("weapon_")
    if "knife" in name or name == "bayonet":
        return "knife"
    if name in {"molotov", "incgrenade", "firebomb", "inferno"}:
        return "inferno"
    return name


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
class Death:
    pass


@dataclass
class RoundStart:
    # Ненулевой seed: приложение запустили посреди раунда, эти убийства уже были.
    seed_kills: int = 0
    counts_multikills: bool = True


@dataclass
class RoundEnd:
    won: bool = False
    hp: int = 0


@dataclass
class MatchWin:
    pass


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


Fact = Kill | Death | RoundStart | RoundEnd | MatchWin | Mvp | Plant | Defuse | Clutch
