"""Случайные задания в соревновательных матчах."""
from __future__ import annotations

import random
from dataclasses import dataclass

from .events import PISTOLS, SNIPERS, Clutch, Defuse, Fact, Headshot, Kill, Mvp, Plant, RoundEnd

METRICS = {
    "kills": "Убийства", "headshots": "Хедшоты", "pistol": "Убийства из пистолета",
    "sniper": "Убийства из AWP или SSG 08", "knife": "Убийства ножом", "zeus": "Убийства из Zeus",
    "fire": "Убийства огнём", "grenade": "Убийства осколочной", "machinegun": "Убийства из M249 или Negev",
    "plant": "Установки бомбы", "defuse": "Обезвреживания", "round_win": "Победы в раундах",
    "mvp": "Звёзды MVP", "clutch": "Клатчи",
}
SCOPES = {"round": "за раунд", "match": "за матч"}


def _m(id_: str, title: str, metric: str, scope: str, target: int, reward: int) -> dict:
    return {"id": id_, "title": title, "metric": metric, "scope": scope, "target": target,
            "reward": reward, "enabled": True}


DEFAULT_POOL = [
    _m("double", "Сделать 2 убийства", "kills", "round", 2, 60),
    _m("triple", "Сделать 3 убийства", "kills", "round", 3, 150),
    _m("heads", "Поставить 2 хедшота", "headshots", "round", 2, 90),
    _m("sidearm", "Убить из пистолета", "pistol", "round", 1, 50),
    _m("scoped", "Сделать 2 убийства из снайперской винтовки", "sniper", "match", 2, 80),
    _m("sapper", "Обезвредить бомбу", "defuse", "match", 1, 120),
    _m("planter", "Установить бомбу 2 раза", "plant", "match", 2, 80),
    _m("wins", "Выиграть 3 раунда", "round_win", "match", 3, 100),
    _m("star", "Получить MVP", "mvp", "match", 1, 90),
    _m("rambo", "Убить из M249 или Negev", "machinegun", "match", 1, 200),
    _m("blade", "Убить ножом", "knife", "match", 1, 300),
]


def matching_metrics(fact: Fact) -> set[str]:
    match fact:
        case Kill(weapon=weapon, headshot=headshot):
            found = {"kills"}
            if headshot:
                found.add("headshots")
            for metric, weapons in (
                ("pistol", PISTOLS), ("sniper", SNIPERS), ("knife", {"knife"}), ("zeus", {"taser"}),
                ("fire", {"inferno"}), ("grenade", {"hegrenade"}), ("machinegun", {"m249", "negev"}),
            ):
                if weapon in weapons:
                    found.add(metric)
            return found
        case Headshot():
            return {"headshots"}
        case Plant():
            return {"plant"}
        case Defuse():
            return {"defuse"}
        case RoundEnd(won=True):
            return {"round_win"}
        case Mvp():
            return {"mvp"}
        case Clutch():
            return {"clutch"}
    return set()


@dataclass
class ActiveMission:
    spec: dict
    progress: int = 0

    def view(self) -> dict:
        return {**self.spec, "progress": self.progress, "scope_label": SCOPES[self.spec["scope"]]}


def draw(config: dict, last_id: str = "") -> ActiveMission | None:
    """Случайное включённое задание, по возможности не то же самое, что в прошлый раз."""
    pool = [m for m in config["pool"] if m["enabled"]]
    fresh = [m for m in pool if m["id"] != last_id] or pool
    return ActiveMission(random.choice(fresh)) if fresh else None
