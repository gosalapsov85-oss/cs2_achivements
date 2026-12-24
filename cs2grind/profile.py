"""Локальный профиль: K/D по режимам и список матчей. Всё лежит в базе на этом компьютере.

ОГРАНИЧЕНИЕ: GSI присылает mode = "competitive" и для Премьера, и для обычного соревновательного матча.
Поэтому режим таких матчей берётся из переключателя в профиле, а у прошлого матча его можно поправить.
"""
from __future__ import annotations

import time

from .config import Config
from .events import Clutch, Death, Fact, Headshot, Kill, MatchLoss, MatchMode, MatchWin, Mvp, RoundEnd
from .storage import Store

MODES = {
    "premier": "Премьер", "competitive": "Соревновательный", "wingman": "Напарники", "deathmatch": "Бой насмерть",
    "casual": "Обычный", "armsrace": "Гонка вооружений", "other": "Другое", "old": "До обновления 0.3",
}
RANKED = ("premier", "competitive")
SOURCES = {
    "premier": "premier", "competitive": "competitive", "scrimcomp5v5": "competitive", "scrimcomp2v2": "wingman",
    "deathmatch": "deathmatch", "casual": "casual", "gungameprogressive": "armsrace",
}
RESUME = 600  # перезапустили программу или вылетели: столько секунд матч ещё считается тем же


class ProfileError(ValueError):
    pass


class Profile:
    def __init__(self, config: Config, store: Store):
        self._config, self._store = config, store
        self._mode = MatchMode()
        self._row: int | None = None

    def forget(self) -> None:
        self._row = None

    def on_fact(self, fact: Fact) -> None:
        """Вызывается внутри transaction() вместе с начислениями."""
        if isinstance(fact, MatchMode):
            self._mode, self._row = fact, None
            return
        if self._mode.kind not in ("match", "deathmatch", "other"):
            return  # мастерская и карты для накрутки в профиль не идут
        match fact:
            case Kill():
                self._add(kills=1, headshots=int(fact.headshot))
            case Headshot():
                self._add(headshots=1)
            case Death():
                self._add(deaths=1)
            case Mvp():
                self._add(mvps=1)
            case Clutch():
                self._add(clutches=1)
            case RoundEnd(won=won) if self._mode.kind == "match":
                self._add(rounds=1, round_wins=int(won))
            case MatchWin(us=us, them=them) | MatchLoss(us=us, them=them) if self._mode.kind == "match":
                won = isinstance(fact, MatchWin)
                self._add(wins=int(won), losses=int(not won))
                self._store.edit_match(self._row, us=us, them=them, finished=1)
                self._row = None

    def _add(self, **values: int) -> None:
        now = time.time()
        if self._row is None:
            source, map_name = self._mode.name, self._mode.map.split("/")[-1]
            self._row = self._store.open_match(source, map_name, now - RESUME)
            if self._row is None:
                mode = SOURCES.get(source, "other")
                if mode == "competitive" and source == "competitive":
                    mode = self._config.section("profile")["ranked"]
                self._row = self._store.add_match(now, source, mode, map_name)
        self._store.count_match(self._row, now, values)

    # ---------- меню ----------
    def set_ranked(self, mode: str) -> None:
        """Во что играю сейчас: новые матчи и тот, что идёт."""
        if mode not in RANKED:
            raise ProfileError("Такого режима нет")
        self._config.set(["profile", "ranked"], mode)
        with self._store.transaction():
            if self._row is not None and self._mode.name == "competitive":
                self._store.edit_match(self._row, mode=mode)

    def move(self, match_id: int, mode: str) -> None:
        if mode not in MODES or mode == "old":
            raise ProfileError("Такого режима нет")
        with self._store.transaction():
            if not self._store.edit_match(match_id, mode=mode):
                raise ProfileError("Матч не найден")

    def remove(self, match_id: int) -> None:
        with self._store.transaction():
            self._store.remove_match(match_id)
            if self._row == match_id:
                self._row = None

    def view(self, limit: int = 20) -> dict:
        totals = {row.pop("mode"): row for row in self._store.match_totals()}
        return {
            "ranked": self._config.section("profile")["ranked"], "labels": MODES,
            "live": self._row, "modes": [{"id": key, "title": title, **totals[key]} for key, title in MODES.items() if key in totals],
            "matches": self._store.matches(limit),
        }
