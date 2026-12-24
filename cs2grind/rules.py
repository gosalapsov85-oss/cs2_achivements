"""Экономика и достижения: превращает игровые факты в кредиты и карточки."""
from __future__ import annotations

import random
import time
from collections import Counter
from typing import Callable

from . import missions
from .achievements import GRIND, RARE, RARE_BY_ID, TIERS
from .antifarm import KillWatch
from .config import Config
from .daily import Daily
from .events import (
    PISTOLS, SNIPERS, WEAPONS, Clutch, Death, Defuse, Fact, Headshot, Kill, MatchLoss, MatchMode, MatchWin, Mvp,
    Plant, RoundEnd, RoundStart,
)
from .forge import Forge
from .levels import Levels
from .money import money
from .profile import Profile
from .storage import Store

NOSCOPE_FALLBACK_KILLS = 3
WORN = "Очень долго на одной карте. Перезайди на неё, и счёт пойдёт дальше"
MULTI_LABELS = {2: "Дабл-килл", 3: "Трипл-килл", 4: "Квадро-килл", 5: "Эйс"}


class Rules:
    def __init__(self, config: Config, store: Store, publish: Callable[[dict], None]):
        self._config = config
        self.store = store
        self._publish = publish
        self._outbox: list[dict] = []
        self.session: Counter[str] = Counter()
        # K/D вне матчей ведётся отдельно для каждого режима.
        self.sides: dict[str, Counter[str]] = {}
        self._watch = KillWatch()
        self.daily = Daily(config, store)
        self.profile = Profile(config, store)
        self.levels, self.forge = Levels(config, store), Forge(config, store)
        self._kill_bonus: float = 0  # прибавка последнего убийства: хедшот может прийти отдельно
        self._dm_price: float = 0  # сколько стоило последнее убийство в DM: хедшот приходит и отдельным пакетом
        # Вне матча (kind == "") правила полные: так работают кнопки debug.
        self.mode = MatchMode()
        self.mission: missions.ActiveMission | None = None
        self._last_mission = ""
        self._start_round(RoundStart())

    def _start_round(self, fact: RoundStart) -> None:
        self._kills = fact.seed_kills
        self._multi = fact.counts_multikills
        table = self._multikill_table()
        self._multi_paid = max((v for n, v in table.items() if n <= self._kills), default=0)
        self._fire_kills = 0
        self._sniper_kills = 0
        self._headshot_row = 0

    def _multikill_table(self) -> dict[int, int]:
        return {int(n): v for n, v in self._config.section("economy")["multikill"].items()}

    def handle(self, fact: Fact, now: float | None = None) -> None:
        """now передаётся для событий игры: по нему ищется накрутка."""
        self._outbox = []
        before, sides = self.session.copy(), {k: v.copy() for k, v in self.sides.items()}
        try:
            with self.store.transaction():
                if not self._suspicious(fact, now):
                    self.profile.on_fact(fact)
                    self._dispatch(fact)
        except Exception:
            self.profile.forget()
            self.session, self.sides = before, sides  # база откатилась, сессия должна совпадать с ней
            raise
        self.flush()

    def flush(self) -> None:
        for event in self._outbox:  # показываем только то, что уже сохранено
            self._publish(event)
        self._outbox = []

    # ---------- накрутка ----------
    def _suspicious(self, fact: Fact, now: float | None) -> bool:
        """True: событие не засчитываем. Смена карты и раунда нужна всегда, иначе собьётся счёт."""
        if isinstance(fact, (MatchMode, RoundStart)):
            if isinstance(fact, MatchMode):
                self._watch.new_map()
            return False
        if self.ban() or self._watch.worn:
            if isinstance(fact, Kill):
                self._kills += 1
            return True
        cfg = self._config.section("antifarm")
        if now is None or not cfg["enabled"] or not isinstance(fact, Kill) or self.mode.kind in ("", "farm"):
            return False
        if self._watch.too_fast(now, cfg):
            self.start_ban("Слишком много убийств за секунду")
            self._kills += 1
            return True
        if self._watch.wear(now, cfg):  # это убийство ещё считается, следующие уже нет
            self._outbox.append({"type": "ban", "minutes": 0, "reason": WORN})
        return False

    def start_ban(self, reason: str) -> None:
        minutes = self._config.section("antifarm")["ban_minutes"]
        # Время обычное, а не monotonic: перезапуск программы паузу не снимает.
        self.store.save_game("ban", {"until": time.time() + minutes * 60, "reason": reason})
        self._watch.calm()
        self._outbox.append({"type": "ban", "minutes": minutes, "reason": reason})

    def ban(self) -> dict | None:
        ban = self.store.game("ban")
        return ban if ban and ban["until"] > time.time() else None

    def paused(self) -> bool:
        return self._watch.worn or self.ban() is not None

    def lift_ban(self) -> None:
        with self.store.transaction():
            self.store.save_game("ban", None)
        self._watch.new_map()

    def new_session(self) -> None:
        self.session.clear()
        self.sides.clear()

    def _dispatch(self, fact: Fact) -> None:
        eco = self._config.section("economy")
        if isinstance(fact, MatchMode):
            self.mode = fact
            self._pay_levels()  # вышли посреди раунда
            self._end_mission()
            return
        if self.mode.kind not in ("", "match") and not isinstance(fact, RoundStart):
            self._side_mode(fact, eco["side_modes"].get(self.mode.kind, 0))
            return
        match fact:
            case Kill():
                self._on_kill(fact, eco)
            case Headshot():
                self._credit(eco["headshot"], "Хедшот")
                self._forge_bonus(eco["headshot"])
                self._count("headshots")
                self._headshot_row += 1
                if self._multi and self._headshot_row >= 3:
                    self._unlock_rare("john_wick")
            case Death():
                self._count("deaths")
                self.session["streak"] = 0
            case RoundStart():
                self._start_round(fact)
                if fact.fresh:
                    if self.mission and self.mission.spec["scope"] == "round":
                        self._end_mission()
                    self._maybe_drop_mission()
            case RoundEnd(won=won, hp=hp):
                self._count("rounds")
                if won:
                    self._count("round_wins")
                    self._credit(eco["round_win"], "Победа в раунде")
                    if 0 < hp <= self._config.section("achievements")["brink_hp"]:
                        self._unlock_rare("on_the_brink")
            case MatchWin():
                self._credit(eco["match_win"], "Победа в матче")
                self._count("match_wins")
                streak = self.store.add_stat("win_streak")
                if streak > 1:  # со второй победы подряд, рост ограничен пятью ступенями
                    self._credit(eco["win_streak"] * min(streak - 1, 5), f"Серия побед: {streak}")
            case MatchLoss():
                self._count("match_losses")
                self.store.set_stat("win_streak", 0)
            case Mvp():
                self._count("mvps")
                self._credit(eco["mvp"], "MVP раунда")
                self.levels.gain(self._config.section("levels")["mvp"])
            case Plant():
                self._count("plants")
                self._credit(eco["plant"], "Бомба установлена")
            case Defuse(ninja=ninja):
                if ninja:
                    # Ниндзя-дефьюз оплачивается вместо обычного, а не вместе с ним.
                    self._count("ninja_defuses")
                    self._credit(eco["ninja_defuse"], "Ниндзя-дефьюз")
                else:
                    self._credit(eco["defuse"], "Бомба обезврежена")
                self._count("defuses")
            case Clutch(versus=versus, approx=approx):
                mark = " (приблизительно)" if approx else ""
                self._credit(eco["clutch"].get(str(versus), 0), f"Клатч 1v{versus}{mark}")
                self._count("clutches")
                if versus >= 5:
                    self._unlock_rare("lone_hero")
        if isinstance(fact, (RoundEnd, Mvp, MatchWin, MatchLoss)):
            self._pay_levels()
            self._outbox.append({"type": "xp"})  # оверлей сам посмотрит, сколько набралось
        self._advance_mission(fact)
        if isinstance(fact, (MatchWin, MatchLoss)):
            self._end_mission()

    def _side_mode(self, fact: Fact, per_kill: float) -> None:
        """DM, мастерская и прочее: плата за убийство и свой K/D, без ачивок и общей статистики."""
        if self.mode.kind == "farm":
            return
        side = self.sides.setdefault(self.mode.kind, Counter())
        if isinstance(fact, Kill):
            side["kills"] += 1
            side["streak"] += 1
            side["headshots"] += fact.headshot
            self._gain_xp(self.mode.kind)
            self._pay_levels()  # раундов тут нет, поэтому сразу
            bonus = self.forge.bonus(fact.weapon)
            self._train(fact.weapon, self.mode.kind)
            if self.mode.kind == "workshop" and self.daily.applies(self.mode.map):
                amount, reason, reached = self.daily.kill(per_kill)
                self._credit(amount, reason)
                if reached:
                    self._outbox.append({"type": "notice", "title": "Забери награду: F8, «Кейсы»", "label": "Цель на день набрана", "icon": "briefcase"})
                return
            if self.mode.kind == "deathmatch":
                eco = self._config.section("economy")
                base = per_kill + eco["dm_weapons"].get(fact.weapon, 0) if per_kill else 0
                self._dm_price = base * (1 + bonus)
                extra = self._dm_price * eco["dm_headshot"] / 100 if fact.headshot else 0
                name = WEAPONS.get(fact.weapon) if self._dm_price > per_kill else ""
                # Половинка десятой округляется в пользу игрока: 1,5 с хедшотом даёт 2,3.
                self._credit(self._dm_price + extra + 1e-6, ("Хедшот в DM" if extra else "Убийство в DM") + (f": {name}" if name else ""))
            else:
                self._credit(per_kill, "Убийство")
        elif isinstance(fact, Headshot):
            side["headshots"] += 1
            if self.mode.kind == "deathmatch":
                extra = self._dm_price * self._config.section("economy")["dm_headshot"] / 100
                self._credit(money(self._dm_price + extra + 1e-6) - money(self._dm_price + 1e-6), "Хедшот в DM")
        elif isinstance(fact, Death):
            side["deaths"] += 1
            side["streak"] = 0

    # ---------- задания ----------
    def _maybe_drop_mission(self) -> None:
        cfg = self._config.section("missions")
        if self.mission or not cfg["enabled"] or not self.mode.competitive:
            return
        if random.random() * 100 < cfg["drop_chance"]:
            self.give_mission()

    def give_mission(self) -> None:
        self.mission = missions.draw(self._config.section("missions"), self._last_mission)
        if self.mission:
            self._last_mission = self.mission.spec["id"]
            self._outbox.append({"type": "mission", "state": "new", **self.mission.view()})

    def _advance_mission(self, fact: Fact) -> None:
        mission = self.mission
        if not mission or mission.spec["metric"] not in missions.matching_metrics(fact):
            return
        mission.progress += 1
        if mission.progress >= mission.spec["target"]:
            self.mission = None
            self._count("missions")
            card = {"type": "mission", "state": "done", **mission.view()}
            self._outbox.append(card)
            card["reward"] = self._credit(mission.spec["reward"], f"Задание: {mission.spec['title']}")

    def _end_mission(self) -> None:
        if self.mission:
            self._outbox.append({"type": "mission", "state": "failed", **self.mission.view()})
            self.mission = None

    # ---------- уровень и прокачка ----------
    def _gain_xp(self, kind: str) -> None:
        self.levels.gain(self._config.section("levels")["xp"].get(kind, 0))

    def _pay_levels(self) -> None:
        for event in self.levels.settle():
            self._outbox.append(event)
            event["reward"] = self._credit(event["reward"], f"Уровень {event['level']}")

    def _train(self, weapon: str, kind: str) -> None:
        level = self.forge.kill(weapon, kind)
        if level:
            self._outbox.append({"type": "notice", "title": f"{WEAPONS[weapon]}: уровень {level}", "label": "Оружие прокачано", "icon": "crossed-pistols"})

    def _forge_bonus(self, paid: float) -> None:
        """Прокачка умножает награду за само убийство: базу, хедшот и надбавку за оружие."""
        self._credit(paid * self._kill_bonus + 1e-6, "Прокачка оружия")

    def _on_kill(self, kill: Kill, eco: dict) -> None:
        self._kill_bonus = self.forge.bonus(kill.weapon)
        self._train(kill.weapon, "match")
        self._gain_xp("match")
        self._credit(eco["kill"], "Убийство")
        self._count("kills")
        self.session["streak"] += 1
        self.session["best_streak"] = max(self.session["best_streak"], self.session["streak"])
        self.store.raise_stat("best_streak", self.session["streak"])

        if kill.headshot:
            self._credit(eco["headshot"], "Хедшот")
            self._count("headshots")
        self._credit(eco["weapons"].get(kill.weapon, 0), f"Оружие: {WEAPONS.get(kill.weapon, kill.weapon)}")
        self._forge_bonus(eco["kill"] + eco["headshot"] * kill.headshot + eco["weapons"].get(kill.weapon, 0))
        if kill.weapon == "knife":
            self._count("knife_kills")
        elif kill.weapon == "taser":
            self._count("zeus_kills")
        elif kill.weapon == "inferno":
            self._count("molotov_kills")

        self._kills += 1
        if self._multi:
            self._pay_multikill(eco)

        self._fire_kills += kill.weapon == "inferno"
        self._headshot_row = self._headshot_row + 1 if kill.headshot else 0
        if self._multi:
            if self._fire_kills >= 2:
                self._unlock_rare("toasted")
            if self._headshot_row >= 3:
                self._unlock_rare("john_wick")

        if kill.weapon in SNIPERS:
            # GSI не знает, был ли открыт прицел, а короткая строка лога не содержит noscope.
            # Ближайший отслеживаемый вариант: 3 убийства из снайперской винтовки за раунд.
            # Если подробные строки есть, засчитывается только настоящий ноускоп.
            self._sniper_kills += not kill.has_flags
            if "noscope" in kill.flags or (self._multi and self._sniper_kills >= NOSCOPE_FALLBACK_KILLS):
                self._unlock_rare("no_scope")
        if "blind" in kill.flags:
            self._unlock_rare("blind_rage")
        if "smoke" in kill.flags:
            self._unlock_rare("through_smoke")
        if "penetrated" in kill.flags:
            self._unlock_rare("wallbang")
        if kill.weapon in PISTOLS and kill.money is not None:
            if kill.money < self._config.section("achievements")["eco_money"]:
                self._unlock_rare("eco_terrorist")

    def _pay_multikill(self, eco: dict) -> None:
        reward = self._multikill_table().get(self._kills)
        if reward is None:
            return
        if eco["multikill_mode"] == "upgrade":
            # Доплачиваем разницу: за раунд с эйсом выходит ровно 400, а не 30+75+150+400.
            amount = money(max(0, reward - self._multi_paid))
        else:
            amount = reward
        self._multi_paid = max(self._multi_paid, reward)
        self._credit(amount, MULTI_LABELS.get(self._kills, f"{self._kills}K"))
        if self._kills == 5:
            self._count("aces")

    # ---------- начисления ----------
    def _count(self, key: str) -> None:
        self.session[key] += 1
        value = self.store.add_stat(key)
        thresholds = self._config.section("achievements")["tiers"].get(key)
        if not thresholds or key in self._config.section("achievements")["disabled"]:
            return
        grind = next(item for item in GRIND if item.id == key)
        rewards = self._config.section("achievements")["tier_rewards"]
        for index, need in enumerate(thresholds[: len(TIERS)]):
            if value >= need and self.store.unlock(key, index + 1):
                self._announce({
                    "id": key, "title": grind.title, "description": f"{grind.unit}: {need}",
                    "style": TIERS[index], "icon": grind.icon, "reward": rewards[index],
                })

    def _credit(self, amount: float, reason: str) -> int | float:
        """Возвращает, сколько начислено вместе с прибавкой за уровень игрока."""
        amount = money(amount)
        if amount <= 0:
            return 0
        amount = self.levels.boosted(amount)
        balance = self.store.add_credits(amount, reason)
        self.session["credits"] = money(self.session["credits"] + amount)
        self._outbox.append({"type": "credit", "amount": amount, "reason": reason, "balance": balance})
        return amount

    def _unlock_rare(self, achievement: str) -> None:
        cfg = self._config.section("achievements")
        if achievement in cfg["disabled"]:
            return
        if self.store.unlock(achievement):
            item = RARE_BY_ID[achievement]
            self._announce({
                "id": item.id, "title": item.title, "description": item.description, "style": item.rarity,
                "icon": item.icon, "reward": cfg["rewards"][item.id],
            })

    def _announce(self, card: dict) -> None:
        event = {"type": "achievement", **card}
        self._outbox.append(event)
        event["reward"] = self._credit(card["reward"], f"Достижение «{card['title']}»")

    def reset(self) -> None:
        self.store.reset()
        self.mission = None
        self.profile.forget()
        self.new_session()
        self._start_round(RoundStart(0, self._multi))

    # ---------- чтение ----------
    def snapshot(self) -> dict:
        with self.store.lock:
            stats, unlocked = self.store.stats(), self.store.unlocked()
            session, mission = dict(self.session), self.mission
            level = self.levels.view()
            sides, ban = {k: dict(v) for k, v in self.sides.items()}, self.ban()
            stats["credits"] = self.store.earned()
            stats["balance"], worn = self.store.shown_balance(), self._watch.worn
        cfg = self._config.section("achievements")
        grind = []
        for item in GRIND:
            thresholds = cfg["tiers"][item.id][: len(TIERS)]
            value = stats.get(item.id, 0)
            tier = max((t for a, t in unlocked if a == item.id), default=0)
            done = tier >= len(thresholds)
            target = thresholds[-1] if done else thresholds[tier]
            grind.append({
                "id": item.id, "title": item.title, "unit": item.unit, "icon": item.icon,
                "enabled": item.id not in cfg["disabled"], "value": value, "tier": tier,
                "tier_name": TIERS[tier - 1] if tier else None, "target": target, "done": done,
                "next_reward": 0 if done else cfg["tier_rewards"][tier],
                "progress": 1.0 if done else min(1.0, value / max(target, 1)), "thresholds": thresholds,
            })
        rare = [{
            "id": item.id, "title": item.title, "description": item.description, "rarity": item.rarity,
            "note": item.note, "icon": item.icon, "reward": cfg["rewards"][item.id],
            "enabled": item.id not in cfg["disabled"],
            "unlocked_at": unlocked.get((item.id, 0)),
        } for item in RARE]
        open_items = [g for g in grind if g["enabled"] and not g["done"]]
        nearest = max(open_items, key=lambda g: (g["progress"], g["value"] - g["target"]), default=None)
        return {
            "balance": stats.pop("balance", 0), "stats": stats, "session": session,
            "sides": sides, "ban": ban, "worn": WORN if worn else None,
            "grind": grind, "rare": rare, "nearest": nearest,
            "mission": mission.view() if mission else None, "level": level,
        }
