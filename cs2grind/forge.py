"""Прокачка оружия: 10 уровней за убийства из него. Каждый прибавляет 0,1 к награде за убийство, на десятом она удваивается."""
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
# Из этого стреляют каждый матч, поэтому уровни в popular_factor раз дороже.
POPULAR = {"ak47", "m4a1", "m4a1_silencer", "awp", "deagle", "usp_silencer", "glock"}
KNOWN = {weapon for _, group in GROUPS for weapon in group}


class Forge:
    def __init__(self, config: Config, store: Store):
        self._config, self._store = config, store
        self._refund()

    def _refund(self) -> None:
        """В 0.4.0 уровни покупались. Теперь они за убийства, потраченное возвращаем один раз."""
        if self._store.game("forge") is None:
            return
        with self._store.transaction():
            spent = self._store.spent("forge")
            if spent > 0:
                self._store.add_credits(spent, "Возврат за прокачку оружия", "forge")
            self._store.save_game("forge", None)

    def needs(self, weapon: str) -> list[int]:
        """Сколько убийств нужно на каждый из десяти уровней."""
        cfg = self._config.section("forge")
        first, last = cfg["first_kills"], cfg["last_kills"]
        steps = [first * (last / first) ** (n / (MAX - 1)) for n in range(MAX)]
        rounded = [int(step / 10 + 0.5) * 10 if first >= 10 else step for step in steps]
        return [max(1, round(step * (cfg["popular_factor"] if weapon in POPULAR else 1))) for step in rounded]

    def _done(self) -> dict[str, float]:
        return self._store.game("guns") or {}

    def bonus(self, weapon: str) -> float:
        """Сколько прибавить к награде: 0.3 — это +30%."""
        return progress(self._done().get(weapon, 0), self.needs(weapon))[0] * self._config.section("forge")["step"]

    def kill(self, weapon: str, kind: str) -> int | None:
        """Засчитывает убийство. Возвращает новый уровень, если он взят."""
        worth = self._config.section("forge")["worth"].get(kind, 0)
        if weapon not in KNOWN or not worth:
            return None
        done, needs = self._done(), self.needs(weapon)
        before = done.get(weapon, 0)
        after = round(before + worth, 2)
        self._store.save_game("guns", {**done, weapon: after})
        level = progress(after, needs)[0]
        return level if level > progress(before, needs)[0] else None

    def view(self) -> dict:
        done, cfg = self._done(), self._config.section("forge")

        def row(weapon: str) -> dict:
            level, have, need = progress(done.get(weapon, 0), self.needs(weapon))
            return {"id": weapon, "name": WEAPONS[weapon], "level": level, "have": have, "need": need, "kills": done.get(weapon, 0), "popular": weapon in POPULAR}

        return {
            "step": cfg["step"], "max": MAX, "worth": cfg["worth"], "factor": cfg["popular_factor"],
            "groups": [{"title": title, "weapons": [row(w) for w in group]} for title, group in GROUPS],
            "cards": [describe(card) for card in self._store.cards()],
        }


def progress(kills: float, needs: list[int]) -> tuple[int, float, int]:
    """Убийства -> (уровень, набрано до следующего, нужно)."""
    for level, need in enumerate(needs):
        if kills < need:
            return level, round(kills, 2), need
        kills = round(kills - need, 2)
    return MAX, needs[-1], needs[-1]
