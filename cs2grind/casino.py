"""Кейсы, апгрейд, бонус дня и магазин. Только виртуальные кредиты, без ввода и вывода.

Исход определяется здесь, на сервере, честным генератором ДО анимации.
Лента и колесо в браузере лишь показывают готовый результат.
"""
from __future__ import annotations

import datetime as dt
import math
import secrets
import time
from typing import Callable

from .config import Config
from .money import floor_money, money, parse
from .motion import draw
from .storage import STARTER_CASES, NotEnoughCredits, Store

MAX_SHOWN = 0.95  # самый большой шанс апгрейда на экране
CHANCE_STEP = 1000  # шансы хранятся в процентах с точностью до 0.001
MAX_OPEN = 5
MAX_AMOUNT = 1_000_000_000
CELLS = 12  # клавиатура C4, 3 на 4


class CasinoError(ValueError):
    pass


def expected_value(prizes: list[dict]) -> float:
    return sum(p["value"] * p["chance"] for p in prizes) / 100


def case_price(prizes: list[dict], margin: float) -> int | float:
    """Цена = средний выигрыш / (1 − маржа). Для 50/50 из 150 и 50 с маржой 1% это 101.

    Пока все призы целые, цена тоже целая; с дробными призами шаг цены 0,1.
    """
    fair = expected_value(prizes)
    steps = 1 if all(p["value"] == int(p["value"]) for p in prizes) else 10
    price = max(1, round(fair / (1 - margin / 100) * steps))
    if margin > 0 and price <= fair * steps + 1e-9:  # округление не должно съедать маржу
        price = math.floor(fair * steps + 1e-9) + 1
    return money(price / steps)


def validate_case(data: dict) -> dict:
    name = str(data.get("name", "")).strip()
    if not 1 <= len(name) <= 40:
        raise CasinoError("Название кейса: от 1 до 40 символов")
    margin = data.get("margin")
    if isinstance(margin, bool) or not isinstance(margin, (int, float)) or not 0 <= margin <= 90:
        raise CasinoError("Маржа должна быть от 0 до 90%")
    raw = data.get("prizes")
    if not isinstance(raw, list) or not 2 <= len(raw) <= 20:
        raise CasinoError("В кейсе должно быть от 2 до 20 призов")
    prizes = []
    for index, prize in enumerate(raw, 1):
        prize = prize if isinstance(prize, dict) else {}
        value, chance = parse(prize.get("value"), 0, 10_000_000), prize.get("chance")
        if value is None:
            raise CasinoError(f"Приз {index}: нужна сумма от 0 до 10 000 000, не точнее 0,1")
        if isinstance(chance, bool) or not isinstance(chance, (int, float)) or not 0.001 <= chance <= 100:
            raise CasinoError(f"Приз {index}: шанс должен быть от 0,001 до 100%")
        prizes.append({
            "name": str(prize.get("name", "")).strip()[:40] or f"Приз {index}",
            "value": value, "chance": round(chance, 3),
        })
    total = sum(round(p["chance"] * CHANCE_STEP) for p in prizes)
    if total != 100 * CHANCE_STEP:
        raise CasinoError(f"Сумма шансов {total / CHANCE_STEP:g}%, а должна быть 100%")
    if expected_value(prizes) <= 0:
        raise CasinoError("Хотя бы один приз должен быть больше нуля")
    return {"name": name, "icon": str(data.get("icon") or "ammo-box"), "margin": margin, "prizes": prizes}


def pick(prizes: list[dict]) -> int:
    ticket = secrets.randbelow(sum(round(p["chance"] * CHANCE_STEP) for p in prizes))
    for index, prize in enumerate(prizes):
        ticket -= round(prize["chance"] * CHANCE_STEP)
        if ticket < 0:
            return index
    raise AssertionError("недостижимо")


class Casino:
    def __init__(self, config: Config, store: Store):
        self._config, self._store = config, store
        self._quick_until = 0.0

    @property
    def _min_stake(self) -> float:
        return self._config.section("casino")["min_stake"]

    def _stake(self, value) -> int | float:
        low = self._min_stake
        stake = parse(value, low, MAX_AMOUNT)
        if stake is None:
            raise CasinoError(f"Минимальная ставка {low:g}, шаг 0,1".replace(".", ","))
        return stake

    def _check_price(self, price: float) -> None:
        if price < self._min_stake:
            raise CasinoError(f"Кейс стоит {price:g}, а минимум {self._min_stake:g}: увеличьте призы".replace(".", ","))

    def cases(self) -> list[dict]:
        out = []
        for case in self._store.cases():
            price, fair = case_price(case["prizes"], case["margin"]), expected_value(case["prizes"])
            out.append({**case, "price": price, "average": round(fair, 2), "return": round(fair / price * 100, 2)})
        return out

    def view(self) -> dict:
        totals = self._store.drop_totals()
        return {
            "cases": self.cases(), "drops": self._store.drops(), "totals": totals,
            "big_win": self._config.section("casino")["big_win"], "min_stake": self._min_stake, "bonus": self.bonus_state(),
        }

    def save_case(self, case_id: int | None, data: dict) -> None:
        case = validate_case(data)
        self._check_price(case_price(case["prizes"], case["margin"]))
        with self._store.transaction():
            if not self._store.save_case(case_id, **case):
                raise CasinoError("Такого кейса уже нет")

    def open(self, case_id: int, count: int) -> dict:
        if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= MAX_OPEN:
            raise CasinoError(f"За раз можно открыть от 1 до {MAX_OPEN} кейсов")
        with self._store.transaction():
            case = self._store.case(case_id)
            if not case:
                raise CasinoError("Такого кейса уже нет")
            price = case_price(case["prizes"], case["margin"])
            self._check_price(price)
            if self._store.stat("balance") < price * count:  # нельзя открывать в счёт будущего выигрыша
                raise NotEnoughCredits
            wins = []
            for _ in range(count):
                self._store.spend(price, f"Кейс «{case['name']}»", "case")
                index = pick(case["prizes"])
                prize = case["prizes"][index]
                if prize["value"]:
                    self._store.add_credits(prize["value"], f"Выпало: {prize['name']}", "case")
                self._store.add_drop(case["name"], prize["name"], price, prize["value"])
                wins.append({"index": index, **prize})
            return {"price": price, "wins": wins, "balance": self._store.stat("balance")}

    def open_free(self, name: str, claim: Callable[[str], None]) -> dict:
        """Кейс с дневного колеса. claim списывает его в той же транзакции."""
        with self._store.transaction():
            claim(name)
            case = next((c for c in self._store.cases() if c["name"] == name), None)
            if not case:  # стартовый кейс удалили или переименовали: берём исходный
                title, icon, margin, prizes = next((c for c in STARTER_CASES if c[0] == name), STARTER_CASES[0])
                case = {"id": 0, "name": title, "icon": icon, "margin": margin,
                        "prizes": [{"name": n, "value": v, "chance": c} for n, v, c in prizes]}
            index = pick(case["prizes"])
            prize, price = case["prizes"][index], case_price(case["prizes"], case["margin"])
            if prize["value"]:
                self._store.add_credits(prize["value"], f"Бесплатный кейс: {prize['name']}", "case")
            self._store.add_drop(case["name"], prize["name"], 0, prize["value"])
            return {"item": {**case, "price": price},
                    "result": {"price": price, "free": True, "wins": [{"index": index, **prize}], "balance": self._store.stat("balance")}}

    def upgrade(self, stake: float, target: float, item_id: int | None = None) -> dict:
        """Ставка против суммы или против товара из магазина."""
        item = self._store.shop_item(item_id) if item_id is not None else None
        if item_id is not None:
            if not item:
                raise CasinoError("Такого товара уже нет")
            target = item["price"]
        stake, target = self._stake(stake), parse(target, 0.1, MAX_AMOUNT)
        if target is None:
            raise CasinoError("Цель: нужно число больше нуля, не точнее 0,1")
        shown, chance = stake / target, self.upgrade_chance(stake, target)
        if not 0.0001 <= shown <= MAX_SHOWN:
            raise CasinoError("Шанс должен быть от 0,01% до 95%: измените ставку или цель")
        with self._store.transaction():
            self._store.spend(stake, "Апгрейд", "upgrade")
            roll = secrets.randbelow(10**9) / 10**9
            won = roll < chance
            # Маржа скрыта: зона на экране шире настоящей. Точку остановки растягиваем под неё, чтобы стрелка
            # всегда вставала там, где и решил бросок: выигрыш в зоне, проигрыш за ней.
            stop = roll / chance * shown if won else shown + (roll - chance) / (1 - chance) * (1 - shown)
            if won:
                if item:
                    self._store.add_purchase({**item, "price": stake})
                else:
                    self._store.add_credits(target, "Апгрейд удался", "upgrade")
            prize = item["name"] if item else f"×{target / stake:.2f}".rstrip("0").rstrip(".")
            self._store.add_drop("Апгрейд", prize, stake, target if won else 0)
            return {"won": won, "roll": stop, "chance": shown, "win": target if won else 0,
                    "balance": self._store.stat("balance")}

    def quick_upgrade(self) -> dict:
        """Апгрейд по клавише: ставка и множитель взяты из настроек, показывает его экран поверх игры."""
        cfg = self._config.section("quick")
        with self._store.lock:
            if time.time() < self._quick_until:
                raise CasinoError("Апгрейд ещё крутится")
            balance = self._store.stat("balance")
            if cfg["stake_mode"] == "all":
                stake = balance
            elif cfg["stake_mode"] == "percent":
                stake = max(self._min_stake, floor_money(balance * cfg["percent"] / 100))
            else:
                stake = cfg["stake"]
            result = self.upgrade(stake, money(math.ceil(stake * cfg["factor"] * 10 - 1e-6) / 10))
            self._quick_until = time.time() + cfg["seconds"] + 1
            self._store.veil(result["win"], cfg["seconds"])
        return {**result, "id": secrets.token_hex(6), "stake": stake, "target": money(stake * cfg["factor"]),
                "seconds": cfg["seconds"], "started": time.time(), "ease": draw(self._config.section("stage")["finish"])}

    def upgrade_chance(self, stake: float, target: float) -> float:
        """Настоящий шанс, с маржой. На экран уходит ставка / цель."""
        return stake / target * (1 - self._config.section("casino")["upgrade_margin"] / 100)

    # ---------- мины на C4 ----------
    def mines_multiplier(self, bombs: int, opened: int, margin: float) -> float:
        """Честный множитель 1 / P(дожить до этой клетки) минус маржа."""
        if not opened:
            return 1.0
        return math.comb(CELLS, opened) / math.comb(CELLS - bombs, opened) * (1 - margin / 100)

    def mines_payout(self, game: dict, opened: int) -> int | float:
        return floor_money(game["stake"] * self.mines_multiplier(game["bombs"], opened, game["margin"]))

    def mines_view(self) -> dict:
        """Где лежат бомбы, до конца партии не выдаём."""
        game, margin = self._store.game("mines"), self._config.section("casino")["mines_margin"]
        out = {
            "margin": margin, "min_stake": self._min_stake, "game": None, "big_win": self._config.section("casino")["big_win"],
            "ladders": {b: [round(self.mines_multiplier(b, k, margin), 4) for k in range(1, CELLS - b + 1)]
                        for b in range(1, CELLS)},
        }
        if game:
            safe = CELLS - game["bombs"]
            out["game"] = {
                "stake": game["stake"], "bombs": game["bombs"], "opened": game["opened"],
                "payout": self.mines_payout(game, len(game["opened"])) if game["opened"] else 0,
                "ladder": [self.mines_payout(game, k) for k in range(1, safe + 1)],
            }
        return out

    def mines_start(self, stake: float, bombs: int) -> dict:
        stake = self._stake(stake)
        if isinstance(bombs, bool) or not isinstance(bombs, int) or not 1 <= bombs < CELLS:
            raise CasinoError(f"Бомбы: нужно целое число от 1 до {CELLS - 1}")
        with self._store.transaction():
            if self._store.game("mines"):
                raise CasinoError("Сначала закончите начатую партию")
            self._store.spend(stake, "Ставка на C4", "mines")
            self._store.save_game("mines", {
                "stake": stake, "bombs": bombs, "opened": [],
                "margin": self._config.section("casino")["mines_margin"],  # смена маржи не влияет на начатую партию
                "cells": sorted(secrets.SystemRandom().sample(range(CELLS), bombs)),
            })
            return {**self.mines_view(), "balance": self._store.stat("balance")}

    def mines_press(self, cell: int) -> dict:
        with self._store.transaction():
            game = self._mines_game()
            if isinstance(cell, bool) or not isinstance(cell, int) or not 0 <= cell < CELLS or cell in game["opened"]:
                raise CasinoError("Эту кнопку нажать нельзя")
            if cell in game["cells"]:
                self._store.save_game("mines", None)
                self._store.add_drop("C4", f"Взрыв, бомб: {game['bombs']}", game["stake"], 0)
                return self._mines_end("boom", game, 0)
            game["opened"].append(cell)
            if len(game["opened"]) == CELLS - game["bombs"]:
                return self._mines_pay(game)
            self._store.save_game("mines", game)
            return {"result": "safe", **self.mines_view(), "balance": self._store.stat("balance")}

    def mines_cash(self) -> dict:
        with self._store.transaction():
            game = self._mines_game()
            if not game["opened"]:
                raise CasinoError("Сначала откройте хотя бы одну кнопку")
            return self._mines_pay(game)

    def _mines_game(self) -> dict:
        game = self._store.game("mines")
        if not game:
            raise CasinoError("Партия ещё не начата")
        return game

    def _mines_pay(self, game: dict) -> dict:
        win = self.mines_payout(game, len(game["opened"]))
        self._store.save_game("mines", None)
        if win:
            self._store.add_credits(win, "C4 обезврежена", "mines")
        self._store.add_drop("C4", f"Открыто {len(game['opened'])}", game["stake"], win)
        return self._mines_end("won", game, win)

    def _mines_end(self, result: str, game: dict, win: int) -> dict:
        return {"result": result, "cells": game["cells"], "opened": game["opened"], "stake": game["stake"], "win": win,
                "balance": self._store.stat("balance")}

    # ---------- бонус дня ----------
    def bonus_state(self) -> dict:
        amount = self._config.section("casino")["daily_bonus"]
        ready = amount > 0 and self._store.stat("bonus_day") < dt.date.today().toordinal()
        return {"amount": amount, "ready": ready}

    def claim_bonus(self) -> int:
        with self._store.transaction():
            state = self.bonus_state()
            if not state["ready"]:
                raise CasinoError("Бонус уже получен, приходите завтра")
            self._store.set_stat("bonus_day", dt.date.today().toordinal())
            self._store.add_credits(state["amount"], "Бонус дня", "bonus")
            return state["amount"]

    # ---------- магазин ----------
    def add_item(self, data: dict) -> None:
        name, price = str(data.get("name", "")).strip(), parse(data.get("price"), 0.1, MAX_AMOUNT)
        if not 1 <= len(name) <= 60:
            raise CasinoError("Название товара: от 1 до 60 символов")
        if price is None:
            raise CasinoError("Цена: нужно число больше нуля, не точнее 0,1")
        with self._store.transaction():
            self._store.add_shop_item(name, price, str(data.get("icon") or "shopping-bag")[:40])

    def buy(self, item_id: int) -> dict:
        with self._store.transaction():
            item = self._store.shop_item(item_id)
            if not item:
                raise CasinoError("Такого товара уже нет")
            self._store.spend(item["price"], f"Покупка: {item['name']}", "shop")
            self._store.add_purchase(item)
            return item
