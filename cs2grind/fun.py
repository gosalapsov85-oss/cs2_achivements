"""Развлечения для стрима: аукцион с таймером и колесо.

Исход решает сервер до прокрутки. Меню, экран поверх игры и OBS получают одно и то же событие
со временем старта, поэтому показывают одну и ту же прокрутку одновременно.
"""
from __future__ import annotations

import random
import secrets
import threading
import time
from bisect import bisect_right
from itertools import accumulate
from typing import Any, Callable

from .config import Config
from .money import money, parse
from .motion import draw
from .storage import Store

MAX_LOTS = 200
MAX_SUM = 1_000_000_000
BRACKET = 16  # больше шестнадцати пар не влезет на экран
STAGES = {1: "Финал", 2: "Полуфинал", 4: "1/4 финала", 8: "1/8 финала"}
EMPTY = {"bracket": None, "lots": [], "next": 1, "until": None, "left": None, "spin": None, "winner": None, "log": []}


class FunError(ValueError):
    pass


def shares(lots: list[dict], equal: bool, knockout: bool) -> list[float]:
    """Доли секторов.

    На выбывание сектор — шанс вылететь: (1 − p) / (n − 1), где p — доля лота в сумме. При такой формуле
    шанс дожить до конца остаётся ровно p, то есть как на обычном колесе, сколько бы ни было раундов.
    """
    weights = [1 if equal else lot["sum"] for lot in lots]
    total = sum(weights)
    if not total:  # очков ещё ни у кого нет
        weights, total = [1] * len(lots), len(lots)
    parts = [w / total for w in weights]
    return [(1 - p) / (len(lots) - 1) for p in parts] if knockout and len(lots) > 1 else parts


class Fun:
    def __init__(self, config: Config, store: Store, publish: Callable[[dict], None]):
        self._config, self._store, self._publish = config, store, publish
        self._lock = threading.RLock()
        self._auto: threading.Timer | None = None
        self._alarm: threading.Timer | None = None
        self._state = {**EMPTY, "lots": [], "log": [], **(store.board("fun") or {})}
        self._arm()

    # ---------- состояние ----------
    def _cfg(self) -> dict:
        return self._config.section("fun")

    def _left(self) -> float:
        s = self._state
        if s["until"]:
            return max(0.0, s["until"] - time.time())
        return s["left"] if s["left"] is not None else self._cfg()["timer_minutes"] * 60

    def spinning(self) -> bool:
        spin = self._state["spin"]
        return bool(spin and time.time() < spin["started"] + spin["seconds"])

    def view(self) -> dict:
        with self._lock:
            s, cfg = self._state, self._cfg()
            active = [lot for lot in s["lots"] if not lot["out"]]
            parts = shares(active, cfg["equal"], False) if active else []
            chance = {lot["id"]: part for lot, part in zip(active, parts)}
            return {
                "lots": [{**lot, "chance": chance.get(lot["id"], 0)} for lot in s["lots"]],
                "sectors": self._sectors(active, cfg) if active else [],
                "total": money(sum(lot["sum"] for lot in s["lots"])),
                "timer": {"running": bool(s["until"]) and self._left() > 0, "until": s["until"], "left": self._left()},
                "bracket": self._bracket_view(), "spin": s["spin"], "winner": s["winner"], "log": s["log"], "auto": self._auto is not None,
                "now": time.time(), "settings": cfg,
            }

    def _save(self) -> dict:
        with self._store.transaction():
            self._store.save_board("fun", self._state)
        self._publish({"type": "fun"})
        return self.view()

    # ---------- лоты ----------
    @staticmethod
    def _name(value: Any) -> str:
        name = " ".join(str(value or "").split())
        if not 1 <= len(name) <= 60:
            raise FunError("Название лота: от 1 до 60 символов")
        return name

    @staticmethod
    def _sum(value: Any, low: float = 0) -> int | float:
        amount = parse(value, low, MAX_SUM)
        if amount is None:
            raise FunError("Сумма: нужно число до 1 000 000 000, не точнее 0,1")
        return amount

    def _lot(self, lot_id: Any) -> dict:
        for lot in self._state["lots"]:
            if lot["id"] == lot_id:
                return lot
        raise FunError("Такого лота уже нет")

    def _leader(self) -> int | None:
        lots = self._state["lots"]
        top = max(lots, key=lambda lot: lot["sum"], default=None)  # при равенстве лидер прежний: он раньше в списке
        return top["id"] if top and top["sum"] > 0 else None

    def _raised(self, before: int | None) -> None:
        """Лидер сменился под конец таймера: даём время ответить."""
        s, cfg = self._state, self._cfg()
        if before is not None and self._leader() != before and s["until"] and 0 < self._left() < cfg["extend_below"]:
            s["until"] += cfg["extend_seconds"]
            self._arm()

    def add(self, items: Any, replace: bool = False) -> dict:
        """Лот с тем же названием не дублируется, а получает сумму сверху."""
        if not isinstance(items, list) or not items:
            raise FunError("Введите название лота")
        clean = [(self._name(i.get("name")), self._sum(i.get("sum", 0))) for i in items if isinstance(i, dict)]
        with self._lock:
            s = self._state
            before = self._leader()
            lots = [] if replace else [dict(lot) for lot in s["lots"]]
            known, new_id = {lot["name"].casefold(): lot for lot in lots}, s["next"]
            for name, amount in clean:
                if lot := known.get(name.casefold()):
                    lot["sum"] = self._sum(money(lot["sum"] + amount))
                    continue
                lot = known[name.casefold()] = {"id": new_id, "name": name, "sum": amount, "out": False, "wins": 0}
                new_id += 1
                lots.append(lot)
            if len(lots) > MAX_LOTS:
                raise FunError(f"Лотов может быть не больше {MAX_LOTS}")
            if replace:
                self.halt()
                s["winner"] = s["bracket"] = None
            s["lots"], s["next"] = lots, new_id
            self._raised(before)
            return self._save()

    def edit(self, lot_id: Any, data: dict) -> dict:
        with self._lock:
            lot, before = self._lot(lot_id), self._leader()
            new = dict(lot)
            if "name" in data:
                new["name"] = self._name(data["name"])
            if "sum" in data:
                new["sum"] = self._sum(data["sum"])
            if "add" in data:
                new["sum"] = self._sum(money(lot["sum"] + self._sum(data["add"], -MAX_SUM)))
            if "out" in data:
                new["out"] = bool(data["out"])
            lot.update(new)
            self._raised(before)
            return self._save()

    def remove(self, lot_id: Any) -> dict:
        with self._lock:
            self._state["lots"].remove(self._lot(lot_id))
            if self._plays(lot_id):  # из сетки выдернули участника: играем заново
                self.halt()
                self._restore()
            return self._save()

    def clear(self) -> dict:
        with self._lock:
            self.halt()
            self._state.update(lots=[], winner=None, spin=None, bracket=None)
            return self._save()

    def restore(self) -> dict:
        """Вернуть выбывших и обнулить счёт побед."""
        with self._lock:
            self.halt()
            self._restore()
            return self._save()

    def _restore(self) -> None:
        self._state["winner"] = self._state["bracket"] = None
        for lot in self._state["lots"]:
            lot.update(out=False, wins=0)

    # ---------- таймер ----------
    def timer(self, action: str, seconds: Any = 0) -> dict:
        with self._lock:
            s, left = self._state, self._left()
            if action == "start":
                s["until"] = time.time() + (left or self._cfg()["timer_minutes"] * 60)
            elif action == "pause":
                s["until"], s["left"] = None, left
            elif action == "reset":
                s["until"] = s["left"] = None
            elif action == "add":
                if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not -86400 <= seconds <= 86400:
                    raise FunError("Неверное время")
                left = min(86400.0, max(0.0, left + seconds))
                if s["until"] and left:
                    s["until"] = time.time() + left
                else:
                    s["until"], s["left"] = None, left
            else:
                raise FunError("Неизвестное действие")
            self._arm()
            return self._save()

    def _arm(self) -> None:
        """Сигнал в конце таймера. Если время вышло, пока приложение было закрыто, молчим."""
        if self._alarm:
            self._alarm.cancel()
            self._alarm = None
        until = self._state["until"]
        if until and until > time.time():
            self._alarm = self._later(until - time.time(), self._time_up)

    def _time_up(self) -> None:
        with self._lock:
            until = self._state["until"]
            if not until or until - time.time() > 0.05:  # таймер успели продлить
                return
            self._state["until"], self._state["left"] = None, 0
            self._save()
            self._publish({"type": "fun_time"})
            if self._cfg()["spin_on_end"]:
                self.try_spin()

    @staticmethod
    def _later(seconds: float, action: Callable[[], None]) -> threading.Timer:
        timer = threading.Timer(seconds, action)
        timer.daemon = True
        timer.start()
        return timer

    # ---------- турнирная сетка ----------
    def _plays(self, lot_id: int) -> bool:
        return any(lot_id in (pair["a"], pair["b"]) for stage in self._state["bracket"] or [] for pair in stage)

    @staticmethod
    def _pairs(ids: list[int]) -> list[dict]:
        """Без пары остаются те, кого не хватило до 2, 4, 8 или 16: они проходят дальше без игры."""
        size = 2
        while size < len(ids):
            size *= 2
        free = size - len(ids)
        pairs = [{"a": i, "b": None, "win": i} for i in ids[:free]]
        rest = ids[free:]
        pairs += [{"a": a, "b": b, "win": None} for a, b in zip(rest[::2], rest[1::2])]
        random.shuffle(pairs)
        return pairs

    def _next_pair(self) -> tuple[dict, str]:
        """Пара, которая играет сейчас. Новую сетку рисуем сами."""
        s = self._state
        if not s["bracket"] or s["winner"]:
            self._restore()
            lots = sorted(s["lots"], key=lambda lot: -lot["sum"])[:BRACKET]
            if len(lots) < 2:
                raise FunError("Для сетки нужно хотя бы два лота")
            ids = [lot["id"] for lot in lots]
            random.shuffle(ids)
            s["bracket"] = [self._pairs(ids)]
        stage = s["bracket"][-1]
        return next(pair for pair in stage if pair["win"] is None), STAGES[len(stage)]

    def _bracket_view(self) -> list[dict] | None:
        names = {lot["id"]: lot["name"] for lot in self._state["lots"]}
        return [{"title": STAGES[len(stage)], "pairs": [
            {"a": names.get(p["a"]), "b": names.get(p["b"]), "win": None if p["win"] is None else "a" if p["win"] == p["a"] else "b"} for p in stage
        ]} for stage in self._state["bracket"] or []] or None

    def _play_pair(self, pair: dict, winner: int) -> str:
        """Записать исход. Возвращает «win» для финала и «pass» для остальных пар."""
        s = self._state
        pair["win"] = winner
        self._lot(pair["b"] if winner == pair["a"] else pair["a"])["out"] = True
        stage = s["bracket"][-1]
        if any(p["win"] is None for p in stage):
            return "pass"
        if len(stage) == 1:
            s["winner"] = self._lot(winner)["name"]
            return "win"
        ids = [p["win"] for p in stage]
        s["bracket"].append([{"a": a, "b": b, "win": None} for a, b in zip(ids[::2], ids[1::2])])
        return "pass"

    # ---------- колесо ----------
    @staticmethod
    def _sectors(active: list[dict], cfg: dict) -> list[dict]:
        parts = shares(active, cfg["equal"], cfg["mode"] == "knockout")
        return [{"id": lot["id"], "name": lot["name"], "share": part} for lot, part in zip(active, parts) if part > 0]

    def halt(self) -> dict:
        """Остановить серию. Текущая прокрутка докрутится."""
        with self._lock:
            if self._auto:
                self._auto.cancel()
                self._auto = None
                self._publish({"type": "fun"})
            return self.view()

    def spin(self) -> dict:
        with self._lock:
            s, cfg = self._state, self._cfg()
            if self.spinning():
                raise FunError("Колесо ещё крутится")
            if self._auto:
                self._auto.cancel()
                self._auto = None
            mode, pair, stage = cfg["mode"], None, ""
            if mode == "bracket":
                pair, stage = self._next_pair()
            elif s["bracket"]:  # ушли из сетки в другой режим: лоты возвращаются
                self._restore()
            active = [lot for lot in s["lots"] if not lot["out"]]
            finished = mode != "classic" and s["winner"]
            if finished or (mode == "knockout" and len(active) < 2):  # новая игра теми же лотами
                self._restore()
                active = list(s["lots"])
            if pair:
                active = [self._lot(pair["a"]), self._lot(pair["b"])]
            if len(active) < 2:
                raise FunError("Для колеса нужно хотя бы два лота" if len(s["lots"]) < 2
                               else "Остался один лот: верните выбывших")
            sectors = self._sectors(active, cfg)
            if pair:  # два лота чередуются по кругу: до конца не видно, на ком встанет
                sectors = [{**sector, "share": sector["share"] / 6} for _ in range(6) for sector in sectors]
            roll = secrets.randbelow(10**9) / 10**9
            edges = list(accumulate(sector["share"] for sector in sectors))
            index = min(bisect_right(edges, roll), len(sectors) - 1)
            hit = self._lot(sectors[index]["id"])

            s["winner"] = None
            result = "win"
            if mode == "knockout":
                hit["out"] = True
                active.remove(hit)
                result = "out"
                if len(active) == 1:
                    s["winner"] = active[0]["name"]
            elif pair:
                result = self._play_pair(pair, hit["id"])
            elif mode == "race":
                hit["wins"] += 1
                result = "point"
                if hit["wins"] >= cfg["race_goal"]:
                    s["winner"] = hit["name"]
            else:
                s["winner"] = hit["name"]
                hit["out"] = cfg["remove_winner"]
            if s["winner"]:
                s["log"] = [{"name": s["winner"], "ts": time.time()}, *s["log"]][:20]

            low, high = sorted((cfg["spin_from"], cfg["spin_to"]))
            seconds = round(random.uniform(low, high), 2)
            last = s["spin"]
            # Стартуем оттуда, где колесо остановилось в прошлый раз.
            turns = round(3 + seconds * 0.6) + ((last["roll"] if last else 0) - roll) % 1
            s["spin"] = {
                "id": secrets.token_hex(6), "sectors": sectors, "index": index, "roll": roll, "turns": turns,
                "seconds": seconds, "started": time.time(), "mode": mode, "result": result, "name": hit["name"],
                "wins": hit["wins"], "goal": cfg["race_goal"], "left": len(active), "winner": s["winner"],
                "ease": draw(self._config.section("stage")["finish"]),
                "stage": f"{stage}: {active[0]['name']} против {active[1]['name']}" if pair else "",
            }
            if mode != "classic" and cfg["auto_next"] and not s["winner"]:
                self._auto = self._later(seconds + cfg["pause"], self._next)
            view = self._save()
            self._publish({"type": "fun_spin", "spin": s["spin"], "now": time.time()})
            return view

    def _next(self) -> None:
        with self._lock:
            if self._auto is None:  # серию остановили в последний момент
                return
            self._auto = None
            self.try_spin()

    def try_spin(self) -> None:
        """Из таймера и по клавише: ошибку некому вернуть, показываем её на экране."""
        try:
            self.spin()
        except FunError as error:
            self._publish({"type": "notice", "title": str(error), "label": "Колесо", "icon": "ticket"})

    def close(self) -> None:
        for timer in (self._auto, self._alarm):
            if timer:
                timer.cancel()
