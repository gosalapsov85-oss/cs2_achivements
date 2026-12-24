"""Ставка на раунд и бесплатные прокруты за эйс и клатч.

Коэффициент считается из счёта матча, последних раундов, статистики игрока и тиммейтов.
Что закрывает лазейки:
- ставить можно только на свою победу, один раз за раунд и до первых перестрелок;
- плохая личная статистика коэффициент не поднимает: сливать ради него бесполезно;
- в слишком лёгком матче ставка закрыта, прибыль и число прокрутов за матч ограничены;
- вышел из матча или закрыл приложение, ставка сгорела.
"""
from __future__ import annotations

import math
import secrets
import time
from bisect import bisect_right
from itertools import accumulate
from typing import Any, Callable

from .casino import CasinoError
from .config import Config
from .events import Clutch, Fact, Kill, MatchMode, RoundEnd, RoundStart
from .money import floor_money, money, parse
from .motion import draw
from .storage import NotEnoughCredits, Store

LOW_COEF = 1.05
RESULT_SECONDS = 8  # сколько блок поверх игры помнит итог ставки
# Приз в долях базы: (множитель, шанс в %, сколько секторов, цвет). Среднее ровно 1.
PRIZES = (
    (0.2, 40, 4, "common"), (0.5, 26, 3, "rare"), (1, 18.5, 2, "epic"),
    (2, 9, 1, "legendary"), (5, 4.5, 1, "mythic"), (10, 2, 1, "diamond"),
)
LAYOUT = (0, 1, 0, 2, 1, 5, 0, 3, 1, 0, 2, 4)
COLORS = {"common": "#7f91a8", "rare": "#5b7bff", "epic": "#b05cff", "legendary": "#ffb224", "mythic": "#f4484f", "diamond": "#4fd8c4"}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def rating(player: dict) -> float:
    """0 — играет ровно, больше нуля — тащит. Логарифм, чтобы 30:10 не весило втрое больше 10:3."""
    good = player["kills"] + player["assists"] / 3 + player["mvps"] / 2
    return _clamp(math.log((good + 4) / (player["deaths"] + 4)), -1.0, 1.0)


def forecast(match: dict) -> dict:
    """Шанс взять раунд и вклад каждой причины."""
    recent, mates = match["recent"][-5:], match["mates"]
    score = 0.9 * math.log((match["us"] + 4) / (match["them"] + 4))
    streak = 0.3 * sum(1 if won else -1 for won in recent) / 5
    mine = 0.3 * max(0.0, rating(match["me"]))
    team = 0.4 * sum(map(rating, mates)) / 4 if mates else 0.0
    chance = _clamp(1 / (1 + math.exp(-(score + streak + mine + team))), 0.12, 0.88)
    return {"chance": chance, "parts": {"score": score, "recent": streak, "me": mine, "mates": team}}


class Bets:
    def __init__(self, config: Config, store: Store, publish: Callable[[dict], None],
                 match: Callable[[], dict | None], paused: Callable[[], bool] = lambda: False):
        self._config, self._store, self._publish = config, store, publish
        self._match, self._paused = match, paused
        self._profit, self._spins, self._busy_until = 0.0, 0, 0.0
        self._kind, self._kills, self._multi, self._ace = "", 0, True, False
        self._last: dict | None = None
        if store.game("bet"):  # приложение закрыли посреди раунда
            self._burn("Приложение закрывали")

    # ---------- ставка ----------
    def odds(self) -> dict:
        """Можно ли поставить прямо сейчас и на каких условиях."""
        cfg, match = self._config.section("bet"), self._match()
        out: dict[str, Any] = {"open": False, "coef": None, "reason": None, "chance": None, "parts": None}
        if not match:
            return {**out, "reason": "Ставки открываются в соревновательном матче"}
        view = forecast(match)
        coef = min(cfg["max_coef"], math.floor((1 - cfg["margin"] / 100) / view["chance"] * 100) / 100)
        out.update(coef=coef, chance=view["chance"], parts=view["parts"])
        if self._store.game("bet"):
            reason = "Ставка уже сделана"
        elif self._paused():
            reason = "Начисления на паузе"
        elif coef < LOW_COEF:
            reason = "Слишком лёгкий матч: ставка закрыта"
        elif self._profit >= cfg["match_profit"]:
            reason = "Предел выигрыша за матч"
        elif not match["open"]:
            reason = "Ставка принимается до начала раунда"
        else:
            reason = None
        return {**out, "open": reason is None, "reason": reason}

    def place(self, stake: Any = None) -> dict:
        cfg = self._config.section("bet")
        low, high = self._config.section("casino")["min_stake"], cfg["max_stake"]
        amount = parse(cfg["stake"] if stake is None else stake, low, high)
        if amount is None:
            raise CasinoError(f"Ставка на раунд: от {low:g} до {high:g}".replace(".", ","))
        with self._store.lock:
            odds = self.odds()
            if not odds["open"]:
                raise CasinoError(odds["reason"])
            # Предел за матч держим и для этой ставки, а не только после неё.
            win = min(floor_money(amount * odds["coef"]), money(amount + cfg["match_profit"] - self._profit))
            bet = {"stake": amount, "coef": odds["coef"], "win": win, "chance": odds["chance"], "placed": time.time()}
            with self._store.transaction():
                self._store.spend(amount, "Ставка на раунд", "bet")
                self._store.save_game("bet", bet)
        self._notice(f"{self._num(amount)} на победу", f"Ставка принята, ×{self._num(odds['coef'])}", "ticket")
        self._publish({"type": "bet"})
        return bet

    def place_by_key(self) -> None:
        try:
            self.place()
        except CasinoError as error:
            self._notice(str(error), "Ставка на раунд", "ticket")
        except NotEnoughCredits:
            self._notice("Не хватает кредитов", "Ставка на раунд", "ticket")

    def _close(self, bet: dict, win: float, result: str) -> None:
        with self._store.transaction():
            self._store.save_game("bet", None)
            if win:
                self._store.add_credits(win, "Ставка на раунд зашла" if result == "won" else "Возврат ставки", "bet")
            if result != "back":
                self._store.add_drop("Ставка на раунд", f"×{self._num(bet['coef'])}", bet["stake"], win)
        self._last = {**bet, "result": result, "ts": time.time()}

    def _settle(self, won: bool) -> None:
        if not (bet := self._store.game("bet")):
            return
        self._close(bet, bet["win"] if won else 0, "won" if won else "lost")
        self._profit = max(0.0, money(self._profit + (bet["win"] if won else 0) - bet["stake"]))
        if won:
            self._publish({"type": "credit", "amount": bet["win"], "reason": "Ставка зашла", "balance": self._store.shown_balance()})
        else:
            self._notice(f"−{self._num(bet['stake'])}", "Ставка не зашла", "ticket")
        self._publish({"type": "bet"})

    def _burn(self, reason: str) -> None:
        if bet := self._store.game("bet"):
            self._close(bet, 0, "lost")
            self._notice(f"−{self._num(bet['stake'])}", f"{reason}: ставка сгорела", "ticket")
            self._publish({"type": "bet"})

    # ---------- события матча ----------
    def on_fact(self, fact: Fact) -> None:
        with self._store.lock:
            self._on_fact(fact)

    def _on_fact(self, fact: Fact) -> None:
        counts = self._kind in ("", "match") and self._multi and not self._paused()
        match fact:
            case MatchMode(kind=kind, competitive=competitive):
                self._burn("Матч прерван")
                self._profit, self._spins, self._ace, self._kills = 0.0, 0, False, 0
                # Вне игры факты бывают только от кнопок debug.
                self._kind = kind if competitive or not kind else "casual"
            case RoundStart(seed_kills=seed, counts_multikills=multi, fresh=fresh):
                self._kills, self._multi, self._ace = seed, multi, False
                if fresh and (bet := self._store.game("bet")):  # конец раунда до нас не дошёл
                    self._close(bet, bet["stake"], "back")
                    self._notice("Итог раунда не пришёл", "Ставка возвращена", "ticket")
                    self._publish({"type": "bet"})
            case Kill():
                self._kills += 1
                if self._kills == 5 and counts:
                    self._ace = True
                    if not self._kind:
                        self._free_spin("Эйс", "ace")
            case RoundEnd(won=won):
                self._settle(won)
                if self._ace and self._kind and counts:  # во время боя экран не закрываем
                    self._free_spin("Эйс", "ace")
                self._ace = False
            case Clutch(versus=versus):
                if counts:
                    self._free_spin(f"Клатч 1v{versus}", f"clutch_{min(5, versus)}")

    # ---------- бесплатный прокрут ----------
    def wheel(self, base: float) -> tuple[list[dict], float]:
        """Секторы и множитель сложности. Против сильных соперников призы больше, в лёгком матче меньше."""
        cfg, match = self._config.section("bonus"), self._match()
        factor = 1.0
        if match:
            factor = _clamp(2 * (1 - forecast(match)["chance"]), 0.5, 1.6) * (1 + 0.15 * max(0.0, rating(match["me"])))
        size = base * factor * (1 - cfg["margin"] / 100)
        sectors = []
        for tier in LAYOUT:
            times, chance, parts, color = PRIZES[tier]
            win = floor_money(size * times)
            sectors.append({"id": tier, "name": f"+{self._num(win)}", "share": chance / parts / 100, "win": win, "color": COLORS[color]})
        return sectors, factor

    def _free_spin(self, title: str, key: str) -> None:
        cfg = self._config.section("bonus")
        if not cfg["enabled"] or self._spins >= cfg["per_match"] or not cfg[key]:
            return
        self._spins += 1
        sectors, factor = self.wheel(cfg[key])
        roll = secrets.randbelow(10**9) / 10**9
        index = min(bisect_right(list(accumulate(s["share"] for s in sectors)), roll), len(sectors) - 1)
        win, now = sectors[index]["win"], time.time()
        started = max(now + 0.8, self._busy_until, self._store.stage_until + 1.9)  # прокруты и апгрейд идут друг за другом
        seconds = cfg["seconds"]
        self._busy_until = started + seconds + 4
        self._store.stage_until = started + seconds + 3
        with self._store.transaction():
            if win:
                self._store.add_credits(win, f"Прокрут: {title}", "bonus")
            self._store.add_drop(title, "Бесплатный прокрут", 0, win)
        self._store.veil(win, started + seconds - now)
        spin = {
            "id": secrets.token_hex(6), "sectors": sectors, "index": index, "roll": roll, "turns": 4 + secrets.randbelow(1000) / 1000,
            "seconds": seconds, "started": started, "mode": "bonus", "result": "win", "name": sectors[index]["name"], "label": title,
            "winner": sectors[index]["name"], "factor": round(factor, 2), "ease": draw(self._config.section("stage")["finish"]),
        }
        self._publish({"type": "bonus_spin", "spin": spin, "now": now})

    # ---------- чтение ----------
    def view(self) -> dict:
        with self._store.lock:
            match, bonus = self._match(), self._config.section("bonus")
            sectors, factor = self.wheel(bonus["ace"])
            return {
                "match": match, "odds": self.odds(), "bet": self._store.game("bet"), "last": self._last,
                "profit": self._profit, "settings": self._config.section("bet"), "min_stake": self._config.section("casino")["min_stake"],
                "bonus": {"left": max(0, bonus["per_match"] - self._spins), "factor": factor, "sectors": sectors, "settings": bonus},
            }

    def panel(self) -> dict | None:
        """Коротко для блока поверх игры: открыта, сделана или чем кончилась. None — показывать нечего."""
        with self._store.lock:
            if bet := self._store.game("bet"):
                return {"state": "placed", **{key: bet[key] for key in ("stake", "coef", "win")}}
            odds, stake = self.odds(), self._config.section("bet")["stake"]
            if odds["open"]:
                return {"state": "open", "stake": stake, "coef": odds["coef"], "win": money(stake * odds["coef"])}
            last = self._last
            if last and time.time() - last["ts"] < RESULT_SECONDS:
                return {"state": last["result"], **{key: last[key] for key in ("stake", "coef", "win")}}
            return None

    def _notice(self, title: str, label: str, icon: str) -> None:
        self._publish({"type": "notice", "title": title, "label": label, "icon": icon})

    @staticmethod
    def _num(value: float) -> str:
        return f"{value:g}".replace(".", ",") if value < 100_000 else f"{value:,.0f}".replace(",", " ")
