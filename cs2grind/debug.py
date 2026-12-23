"""Эмуляция событий для проверки без игры. Работает только с --debug и отдельной базой."""
from __future__ import annotations

from .achievements import RARE
from .events import Clutch, Death, Defuse, Fact, Kill, MatchLoss, MatchWin, Mvp, Plant, RoundEnd, RoundStart


def _ace() -> list[Fact]:
    return [RoundStart(), *(Kill("ak47", headshot=i % 2 == 0) for i in range(5))]


SCENARIOS: dict[str, tuple[str, list[Fact]]] = {
    "kill": ("Убийство", [Kill("ak47")]),
    "headshot": ("Хедшот", [Kill("ak47", headshot=True)]),
    "knife": ("Нож", [Kill("knife")]),
    "zeus": ("Zeus", [Kill("taser")]),
    "ace": ("Эйс", _ace()),
    "death": ("Смерть", [Death()]),
    "round_win": ("Победа в раунде", [RoundEnd(True, 100), RoundStart()]),
    "match_win": ("Победа в матче", [MatchWin()]),
    "match_loss": ("Поражение", [MatchLoss()]),
    "m249": ("M249", [Kill("m249")]),
    "mvp": ("MVP", [Mvp()]),
    "plant": ("Плант", [Plant()]),
    "defuse": ("Дефьюз", [Defuse()]),
    "ninja": ("Ниндзя-дефьюз", [Defuse(ninja=True)]),
    "clutch2": ("Клатч 1v2", [Clutch(2)]),
    "clutch3": ("Клатч 1v3", [Clutch(3)]),
    "clutch4": ("Клатч 1v4", [Clutch(4)]),
    "clutch5": ("Клатч 1v5", [Clutch(5)]),
    "toasted": ("2 молотовым", [RoundStart(), Kill("inferno"), Kill("inferno")]),
    "noscope": ("Ноускоп", [Kill("awp", flags={"noscope"}, has_flags=True)]),
    "blind": ("Вслепую", [Kill("ak47", flags={"blind"}, has_flags=True)]),
    "smoke": ("Через дым", [Kill("ak47", flags={"smoke"}, has_flags=True)]),
    "wallbang": ("Прострел", [Kill("ak47", flags={"penetrated"}, has_flags=True)]),
    "john_wick": ("3 хедшота", [RoundStart(), *(Kill("ak47", headshot=True) for _ in range(3))]),
    "brink": ("Победа с 4 HP", [RoundEnd(True, 4), RoundStart()]),
    "eco": ("Пистолет на эко", [Kill("glock", money=800)]),
}

STYLES = ("bronze", "silver", "gold", "platinum", "diamond", "common", "rare", "epic", "legendary", "mythic")


def preview(style: str) -> dict:
    """Карточка без записи прогресса: разовые достижения иначе не посмотреть повторно."""
    item = next((r for r in RARE if r.rarity == style), None)
    return {
        "type": "achievement", "id": "preview", "style": style, "reward": 0,
        "icon": item.icon if item else "death-skull",
        "title": item.title if item else "Охотник",
        "description": item.description if item else "Пробная карточка",
    }
