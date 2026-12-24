"""Уровень игрока: опыт за свои убийства и MVP. Победы и счёт команды на него не влияют."""
from __future__ import annotations

import secrets
import time

from .config import Config
from .events import WEAPONS
from .money import floor_money, money
from .storage import Store

MAX_LEVEL = 100
# редкость: (название, вес). Вес 0: такая карточка выпадает только на круглых уровнях.
RARITIES = {"blue": ("Армейская", 60), "purple": ("Запрещённая", 26), "pink": ("Засекреченная", 10), "red": ("Тайная", 3.5), "gold": ("Особая", 0.5)}
STYLES = {"blue": "common", "purple": "rare", "pink": "epic", "red": "legendary", "gold": "mythic"}  # рамка всплывающей карточки
AT_LEAST = {25: "pink", 50: "red", 75: "red", 100: "gold"}
FINISHES = ("Гроза", "Песок", "Чернила", "Ржавчина", "Маки", "Полярная ночь", "Чешуя", "Калька", "Янтарь", "Медуза", "Тигр", "Асфальт")
GUNS = tuple(key for key in WEAPONS if key not in ("inferno", "flashbang", "smokegrenade", "decoy", "hegrenade", "taser"))


class Levels:
    def __init__(self, config: Config, store: Store):
        self._config, self._store = config, store

    def need(self, level: int, cfg: dict | None = None) -> int:
        """Опыт от этого уровня до следующего: растёт на один и тот же процент."""
        cfg = cfg or self._config.section("levels")
        first, last = cfg["first"], cfg["last"]
        return max(1, round(first * (last / first) ** ((level - 1) / (MAX_LEVEL - 2))))

    def steps(self) -> list[int]:
        cfg = self._config.section("levels")
        return [self.need(level, cfg) for level in range(1, MAX_LEVEL)]

    def enabled(self) -> bool:
        return self._config.section("levels")["enabled"]

    def boost(self) -> int:
        """Прибавка ко всему заработку в игре, %: растёт на каждом десятом уровне."""
        return self._store.stat("level") // 10 * self._config.section("levels")["boost"] if self.enabled() else 0

    def boosted(self, amount: float) -> int | float:
        """Прибавка от 0,1 меньше десятой: копим остаток, чтобы и в мастерской она не терялась."""
        percent = self.boost()
        if not percent:
            return amount
        exact = amount * percent / 100 + self._store.stat("boost_rest")
        extra = floor_money(exact)
        self._store.set_stat("boost_rest", max(0, round(exact - extra, 4)))
        return money(amount + extra)

    def gain(self, amount: float) -> None:
        if self.enabled() and amount > 0:
            self._store.add_stat("xp", money(amount))

    def settle(self) -> list[dict]:
        """Выдаёт награды за набранные уровни. Каждый уровень оплачивается один раз."""
        cfg, out = self._config.section("levels"), []
        reached, paid = position(self._store.stat("xp"), self.steps())[0], max(1, self._store.stat("level"))
        for level in range(paid + 1, reached + 1):
            card = self._card(level) if cfg["card_every"] and level % cfg["card_every"] == 0 else None
            out.append({"type": "level", "level": level, "reward": money(cfg["reward"] + cfg["reward_step"] * level), "card": card,
                        "boost": level // 10 * cfg["boost"] if level % 10 == 0 else 0})
        if out:
            self._store.set_stat("level", reached)
        return out

    def _card(self, level: int) -> dict:
        order = list(RARITIES)
        allowed = order[order.index(AT_LEAST.get(level, order[0])):]
        ticket, rarity = secrets.randbelow(10**6) / 10**6 * sum(RARITIES[key][1] for key in allowed), allowed[-1]
        for key in allowed:
            ticket -= RARITIES[key][1]
            if ticket < 0:
                rarity = key
                break
        card = {"weapon": secrets.choice(GUNS), "finish": secrets.randbelow(len(FINISHES)), "rarity": rarity, "level": level}
        self._store.add_card(time.time(), **card)
        return describe(card)

    def view(self) -> dict:
        steps, xp = self.steps(), self._store.stat("xp")
        level, have, need = position(xp, steps)
        return {"enabled": self.enabled(), "xp": xp, "level": level, "have": have, "need": need, "max": MAX_LEVEL, "steps": steps, "boost": self.boost()}


def position(xp: float, steps: list[int]) -> tuple[int, float, int]:
    """Опыт -> (уровень, набрано на нём, нужно). На последнем полоска полная."""
    for level, need in enumerate(steps, 1):
        if xp < need:
            return level, money(xp), need
        xp -= need
    return MAX_LEVEL, steps[-1], steps[-1]


def describe(card: dict) -> dict:
    return {**card, "name": WEAPONS.get(card["weapon"], card["weapon"]), "finish_name": FINISHES[card["finish"] % len(FINISHES)],
            "rarity_style": STYLES[card["rarity"]], "rarity_name": RARITIES[card["rarity"]][0]}
