"""Экономика и достижения: превращает игровые факты в кредиты и карточки."""
from __future__ import annotations

from collections import Counter
from typing import Callable

from .achievements import GRIND, RARE, RARE_BY_ID, TIERS
from .config import Config
from .events import (
    PISTOLS, SNIPERS, Clutch, Death, Defuse, Fact, Kill, MatchWin, Mvp, Plant, RoundEnd, RoundStart,
)
from .storage import Store

NOSCOPE_FALLBACK_KILLS = 3
MULTI_LABELS = {2: "Дабл-килл", 3: "Трипл-килл", 4: "Квадро-килл", 5: "Эйс"}


class Rules:
    def __init__(self, config: Config, store: Store, publish: Callable[[dict], None]):
        self._config = config
        self._store = store
        self._publish = publish
        self._outbox: list[dict] = []
        self.session: Counter[str] = Counter()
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

    def handle(self, fact: Fact) -> None:
        self._outbox = []
        before = self.session.copy()
        try:
            with self._store.transaction():
                self._dispatch(fact)
        except Exception:
            self.session = before  # база откатилась, сессия должна совпадать с ней
            raise
        for event in self._outbox:  # показываем только то, что уже сохранено
            self._publish(event)

    def _dispatch(self, fact: Fact) -> None:
        eco = self._config.section("economy")
        match fact:
            case Kill():
                self._on_kill(fact, eco)
            case Death():
                self._count("deaths")
                self.session["streak"] = 0
            case RoundStart():
                self._start_round(fact)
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
            case Mvp():
                self._count("mvps")
                self._credit(eco["mvp"], "MVP раунда")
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

    def _on_kill(self, kill: Kill, eco: dict) -> None:
        self._credit(eco["kill"], "Убийство")
        self._count("kills")
        self.session["streak"] += 1
        self.session["best_streak"] = max(self.session["best_streak"], self.session["streak"])
        self._store.raise_stat("best_streak", self.session["streak"])

        if kill.headshot:
            self._credit(eco["headshot"], "Хедшот")
            self._count("headshots")
        if kill.weapon == "knife":
            self._credit(eco["knife"], "Убийство ножом")
            self._count("knife_kills")
        elif kill.weapon == "taser":
            self._credit(eco["zeus"], "Убийство из Zeus")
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
            amount = max(0, reward - self._multi_paid)
        else:
            amount = reward
        self._multi_paid = max(self._multi_paid, reward)
        self._credit(amount, MULTI_LABELS.get(self._kills, f"{self._kills}K"))
        if self._kills == 5:
            self._count("aces")

    # ---------- начисления ----------
    def _count(self, key: str) -> None:
        self.session[key] += 1
        value = self._store.add_stat(key)
        thresholds = self._config.section("achievements")["tiers"].get(key)
        if not thresholds:
            return
        grind = next(item for item in GRIND if item.id == key)
        rewards = self._config.section("achievements")["tier_rewards"]
        for index, need in enumerate(thresholds[: len(TIERS)]):
            if value >= need and self._store.unlock(key, index + 1):
                self._announce({
                    "id": key, "title": grind.title, "description": f"{grind.unit}: {need}",
                    "style": TIERS[index], "reward": rewards[index],
                })

    def _credit(self, amount: int, reason: str) -> None:
        if amount <= 0:
            return
        balance = self._store.add_credits(amount, reason)
        self.session["credits"] += amount
        self._outbox.append({"type": "credit", "amount": amount, "reason": reason, "balance": balance})

    def _unlock_rare(self, achievement: str) -> None:
        if self._store.unlock(achievement):
            item = RARE_BY_ID[achievement]
            self._announce({
                "id": item.id, "title": item.title, "description": item.description, "style": item.rarity,
                "reward": self._config.section("achievements")["rarity_rewards"][item.rarity],
            })

    def _announce(self, card: dict) -> None:
        self._outbox.append({"type": "achievement", **card})
        self._credit(card["reward"], f"Достижение «{card['title']}»")

    def reset(self) -> None:
        self._store.reset()
        self.session.clear()
        self._start_round(RoundStart(0, self._multi))

    # ---------- чтение ----------
    def snapshot(self) -> dict:
        with self._store.lock:
            stats, unlocked = self._store.stats(), self._store.unlocked()
            session = dict(self.session)
        cfg = self._config.section("achievements")
        grind = []
        for item in GRIND:
            thresholds = cfg["tiers"][item.id][: len(TIERS)]
            value = stats.get(item.id, 0)
            tier = max((t for a, t in unlocked if a == item.id), default=0)
            done = tier >= len(thresholds)
            target = thresholds[-1] if done else thresholds[tier]
            grind.append({
                "id": item.id, "title": item.title, "unit": item.unit, "value": value, "tier": tier,
                "tier_name": TIERS[tier - 1] if tier else None, "target": target, "done": done,
                "next_reward": 0 if done else cfg["tier_rewards"][tier],
                "progress": 1.0 if done else min(1.0, value / max(target, 1)), "thresholds": thresholds,
            })
        rare = [{
            "id": item.id, "title": item.title, "description": item.description, "rarity": item.rarity,
            "note": item.note, "reward": cfg["rarity_rewards"][item.rarity],
            "unlocked_at": unlocked.get((item.id, 0)),
        } for item in RARE]
        open_items = [g for g in grind if not g["done"]]
        nearest = max(open_items, key=lambda g: (g["progress"], g["value"] - g["target"]), default=None)
        return {
            "balance": stats.pop("balance", 0), "stats": stats, "session": session,
            "grind": grind, "rare": rare, "nearest": nearest,
        }
