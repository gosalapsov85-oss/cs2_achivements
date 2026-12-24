"""Прокачка оружия: 10 уровней, каждый прибавляет 0,1 к награде за убийство, на десятом она удваивается."""
from __future__ import annotations

from .config import Config
from .events import WEAPONS
from .levels import describe
from .storage import Store

MAX = 10
GROUPS = (
    ("Винтовки", ("ak47", "m4a1", "m4a1_silencer", "galilar", "famas", "sg556", "aug")),
    ("Снайперские", ("awp", "ssg08", "scar20", "g3sg1")),
    ("Пистолеты", ("deagle", "usp_silencer", "glock", "hkp2000", "p250", "fiveseven", "tec9", "cz75a", "elite", "revolver")),
    ("Пистолеты-пулемёты", ("mac10", "mp9", "mp7", "mp5sd", "ump45", "p90", "bizon")),
    ("Дробовики и пулемёты", ("nova", "xm1014", "mag7", "sawedoff", "negev", "m249")),
    ("Остальное", ("knife", "taser", "hegrenade", "inferno")),
)
KNOWN = {weapon for _, group in GROUPS for weapon in group}


class ForgeError(ValueError):
    pass


class Forge:
    def __init__(self, config: Config, store: Store):
        self._config, self._store = config, store

    def levels(self) -> dict[str, int]:
        return self._store.game("forge") or {}

    def bonus(self, weapon: str) -> float:
        """Сколько прибавить к награде: 0.3 — это +30%."""
        level = self.levels().get(weapon, 0)
        return 0.0 if not level else level * self._config.section("forge")["step"]

    def costs(self) -> list[int]:
        cfg = self._config.section("forge")
        grow = (cfg["last"] / cfg["first"]) ** (1 / (MAX - 1))
        return [int(cfg["first"] * grow**n / 50 + 0.5) * 50 for n in range(MAX)]

    def upgrade(self, weapon: str) -> dict:
        if weapon not in KNOWN:
            raise ForgeError("Такого оружия нет")
        with self._store.transaction():
            levels = self.levels()
            level = levels.get(weapon, 0)
            if level >= MAX:
                raise ForgeError("Уже максимум")
            price = self.costs()[level]
            self._store.spend(price, f"Прокачка: {WEAPONS[weapon]}, уровень {level + 1}", "forge")
            self._store.save_game("forge", {**levels, weapon: level + 1})
        return {"weapon": weapon, "name": WEAPONS[weapon], "level": level + 1, "price": price}

    def view(self) -> dict:
        levels = self.levels()
        return {
            "costs": self.costs(), "step": self._config.section("forge")["step"], "max": MAX,
            "groups": [{"title": title, "weapons": [{"id": w, "name": WEAPONS[w], "level": levels.get(w, 0)} for w in group]} for title, group in GROUPS],
            "cards": [describe(card) for card in self._store.cards()],
        }
