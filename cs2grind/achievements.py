"""Каталог достижений. Пороги и награды лежат в config.json."""
from __future__ import annotations

from dataclasses import dataclass

RARITY_REWARDS = {"common": 100, "rare": 500, "epic": 1000, "legendary": 2500, "mythic": 5000}
TIERS = ("bronze", "silver", "gold", "platinum", "diamond")


@dataclass(frozen=True)
class Grind:
    id: str  # совпадает с ключом статистики и ключом achievements.tiers в config.json
    title: str
    unit: str
    icon: str


@dataclass(frozen=True)
class Rare:
    id: str
    title: str
    description: str
    rarity: str
    icon: str
    note: str = ""  # честно говорим, как событие отслеживается без подробного лога


GRIND = (
    Grind("kills", "Охотник", "Убийства", "death-skull"),
    Grind("headshots", "Точно в голову", "Хедшоты", "headshot"),
    Grind("match_wins", "Победитель", "Победы в матчах", "laurels-trophy"),
    Grind("aces", "Один на пятерых", "Эйсы", "card-ace-spades"),
    Grind("clutches", "Хладнокровие", "Выигранные клатчи", "spartan-helmet"),
    Grind("knife_kills", "Острый аргумент", "Убийства ножом", "bowie-knife"),
    Grind("defuses", "Сапёр", "Обезвреженные бомбы", "time-bomb"),
    Grind("molotov_kills", "Поджигатель", "Убийства огнём", "molotov"),
)

RARE = (
    Rare("toasted", "Поджаренные", "2 убийства огнём за один раунд", "mythic", "burning-skull",
         "Без лога оружие определяется по недавнему броску"),
    Rare("no_scope", "Без прицела", "Ноускоп из AWP или SSG 08", "mythic", "sight-disabled",
         "Без флага noscope в логе: 3 убийства из AWP/SSG за раунд"),
    Rare("blind_rage", "Слепой гнев", "Убить врага, будучи ослеплённым", "legendary", "blindfold"),
    Rare("lone_hero", "Герой-одиночка", "Выиграть клатч 1v5", "legendary", "spartan",
         "Без лога: выжить, сделать эйс и закончить им раунд"),
    Rare("through_smoke", "Сквозь дым", "Убийство через дым", "epic", "smoke-bomb",
         "Без лога: убийство, когда вы сами стоите в дыму"),
    Rare("wallbang", "Прострел", "Убийство прострелом", "epic", "bullet-impacts",
         "Без лога: два убийства одной пулей"),
    Rare("john_wick", "Джон Уик", "3 хедшота подряд за раунд", "epic", "crossed-pistols"),
    Rare("on_the_brink", "На грани", "Выиграть раунд, имея не больше 10 HP", "rare", "heart-beats"),
    Rare("eco_terrorist", "Эко-террорист", "Убийство из пистолета, когда денег меньше $2000", "rare", "pistol-gun"),
)
RARE_BY_ID = {item.id: item for item in RARE}
