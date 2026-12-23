"""Каталог достижений. Пороги и награды лежат в config.json."""
from __future__ import annotations

from dataclasses import dataclass

TIERS = ("bronze", "silver", "gold", "platinum", "diamond")


@dataclass(frozen=True)
class Grind:
    id: str  # совпадает с ключом статистики и ключом achievements.tiers в config.json
    title: str
    unit: str


@dataclass(frozen=True)
class Rare:
    id: str
    title: str
    description: str
    rarity: str
    note: str = ""  # честно говорим, как событие отслеживается без подробного лога


GRIND = (
    Grind("kills", "Охотник", "Убийства"),
    Grind("headshots", "Точно в голову", "Хедшоты"),
    Grind("match_wins", "Победитель", "Победы в матчах"),
    Grind("aces", "Один на пятерых", "Эйсы"),
    Grind("clutches", "Хладнокровие", "Выигранные клатчи"),
    Grind("knife_kills", "Острый аргумент", "Убийства ножом"),
    Grind("defuses", "Сапёр", "Обезвреженные бомбы"),
    Grind("molotov_kills", "Поджигатель", "Убийства огнём"),
)

RARE = (
    Rare("toasted", "Поджаренные", "2 убийства огнём за один раунд", "mythic",
         "Без лога оружие определяется по недавнему броску"),
    Rare("no_scope", "Без прицела", "Ноускоп из AWP или SSG 08", "mythic",
         "Без флага noscope в логе: 3 убийства из AWP/SSG за раунд"),
    Rare("blind_rage", "Слепой гнев", "Убить врага, будучи ослеплённым", "legendary"),
    Rare("lone_hero", "Герой-одиночка", "Выиграть клатч 1v5", "legendary",
         "Без лога: выжить, сделать эйс и закончить им раунд"),
    Rare("through_smoke", "Сквозь дым", "Убийство через дым", "epic",
         "Без лога: убийство, когда вы сами стоите в дыму"),
    Rare("wallbang", "Прострел", "Убийство прострелом", "epic",
         "Без лога: два убийства одной пулей"),
    Rare("john_wick", "Джон Уик", "3 хедшота подряд за раунд", "epic"),
    Rare("on_the_brink", "На грани", "Выиграть раунд, имея не больше 10 HP", "rare"),
    Rare("eco_terrorist", "Эко-террорист", "Убийство из пистолета, когда денег меньше $2000", "rare"),
)
RARE_BY_ID = {item.id: item for item in RARE}
