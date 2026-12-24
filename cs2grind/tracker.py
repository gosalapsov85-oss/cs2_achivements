"""Сводит GSI и console.log в единый поток игровых фактов.

GSI — основной источник: он надёжно сообщает, СКОЛЬКО убийств у игрока.
Лог — уточняющий: он знает, КАК сделано убийство, и кто ещё жив.
Одно убийство приходит из обоих источников, поэтому они сопоставляются (см. _add_*_kill).

Класс не создаёт потоков и не читает часы: время передаётся снаружи.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from .antifarm import is_farm_map
from .config import Config
from .events import (
    Clutch, Death, Defuse, Fact, Headshot, Kill, MatchLoss, MatchMode, MatchWin, Mvp, Plant, RoundEnd, RoundStart, normalize_weapon,
)
from .logparser import LogAction, LogKill, LogStatus

log = logging.getLogger(__name__)
OFFICIAL = ("de_", "cs_", "ar_")  # так начинаются имена всех карт Valve
COMPETITIVE = {"competitive", "scrimcomp2v2", "scrimcomp5v5"}
CREDIT_TTL = 5.0          # сколько ждём строку лога для убийства, засчитанного по GSI
BET_WINDOW = 5.0           # столько секунд после старта раунда ещё можно поставить
ROUND_END_DELAY = 1.0     # даём логу дописать последние убийства раунда
LOG_TRUST = 3             # столько раз подряд ждём молчащий лог, потом перестаём
LATE_HEADSHOT = 1.0       # столько ждём счётчик хедшотов после убийства
FIRE_WINDOW = 1.5         # выстрел считается причиной убийства
HE_WINDOW = 3.0
MOLOTOV_WINDOW = 10.0     # полёт плюс время горения
PLANT_WINDOW = 6.0        # GSI может присылать bomb=planted с задержкой
DEFUSE_WINDOW = (1.0, 3.0)


def _int(value: Any, default: int | None = None) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _line(stats: dict) -> dict:
    """Строка таблицы счёта."""
    return {key: _int(stats.get(key), 0) for key in ("kills", "deaths", "assists", "mvps")}


@dataclass
class _PendingKill:
    kill: Kill
    due: float


@dataclass
class _Own:
    """Последнее известное состояние самого игрока."""
    kills: int
    kills_are_per_round: bool
    deaths: int
    assists: int
    mvps: int
    score: int
    round_kills: int
    round_hs: int
    hp: int
    money: int | None
    flashed: int
    smoked: int
    weapons: dict[str, dict]
    seen_at: float


@dataclass
class _Round:
    kill_times: list[float] = field(default_factory=list)
    deaths: list[tuple[str, str, str, str]] = field(default_factory=list)  # (убийца, сторона, жертва, сторона)
    planted: bool = False
    defused: bool = False
    ended: bool = False


class Tracker:
    def __init__(self, config: Config, emit: Callable[[Fact], None]):
        self._config = config
        self._emit = emit
        self.log_online = False
        self.log_killfeed = False
        self._log_trust = 0  # больше нуля: лог приносил убийства, строку есть смысл ждать
        self.name = ""
        self.steamid = ""
        self.map_name = ""
        self._reset_match()

    def _reset_match(self) -> None:
        self._own: _Own | None = None
        self._team = ""
        self._mode = ""
        self._sent_mode = None
        self._logged = None
        self._bot_kills = [0, 0]  # с начала карты: по табло и по счётчику раунда
        self._round_started_at = -1e9
        self._map_phase: str | None = None
        self._round_phase: str | None = None
        self._bomb: str | None = None
        self._scores = 0
        self._alive: tuple[int, int] | None = None
        self._score = {"CT": 0, "T": 0}
        self._results: list[bool] = []            # чем кончились раунды при нас
        self._mates: dict[str, dict] = {}         # steamid -> последняя увиденная статистика
        self._table: dict = {"kills": 0, "deaths": 0, "assists": 0, "mvps": 0}
        self._live_at = -1e9
        self._round = _Round()
        self._relation: dict[str, str] = {}   # ник -> ally/enemy
        self._pending: list[_PendingKill] = []
        # Засчитаны по логу, ждут GSI. Без таймаута: если молотов убил врага уже после
        # смерти игрока, GSI сообщит об этом только в следующем раунде.
        self._log_first = 0
        self._away = False                    # GSI показывает другого игрока
        self._gsi_first: list[float] = []     # засчитаны по GSI, ждут лог
        self._body: list[float] = []          # из них без хедшота: он может прийти следом
        self._deferred: list[tuple[float, Callable[[], None]]] = []
        self._last_fire = ("", -1e9)
        self._he_at = self._molotov_at = self._c4_at = -1e9
        self._score_bonus = (-1e9, 0)
        self._defused_at = -1e9
        self.log_killfeed = False

    # ---------- общее ----------
    @property
    def in_match(self) -> bool:
        return bool(self.map_name)

    def _is_workshop(self) -> bool:
        """CS2 может прислать и workshop/3070244462/aim_botz, и просто aim_botz."""
        name = self.map_name.lower()
        return bool(name) and ("workshop" in name or self._mode == "custom" or not name.startswith(OFFICIAL))

    def _active(self) -> bool:
        if self._is_workshop():  # тренировочные карты держат бесконечную разминку
            return True
        if self._map_phase == "warmup":
            return self._config.section("tracking")["count_warmup"]
        return self._map_phase is not None

    def _reward_kind(self) -> str:
        farm = self._config.section("antifarm")
        if farm["enabled"] and is_farm_map(self.map_name, farm["maps"]):
            return "farm"
        if self._is_workshop():
            return "workshop"
        if self._is_round_mode():
            return "match"
        # GSI не сообщает, боты против нас или люди: матч с ботами оплачивается как обычный.
        return "deathmatch" if self._mode == "deathmatch" else "other"

    def _is_round_mode(self) -> bool:
        return self._mode in self._config.section("tracking")["round_modes"]

    def match_info(self, now: float) -> dict | None:
        """Соревновательный матч глазами игрока. None, если его нет."""
        if self._mode not in COMPETITIVE or not self._active() or not self._team or self._reward_kind() != "match":
            return None
        early = self._round_phase == "freezetime" or (
            self._round_phase == "live" and now - self._live_at <= BET_WINDOW and not self._away
            and self._own is not None and self._own.hp > 0 and not self._own.round_kills)
        return {
            "map": self.map_name.split("/")[-1], "us": self._score[self._team], "them": self._score["T" if self._team == "CT" else "CT"],
            "me": {"name": self.name, **self._table}, "mates": list(self._mates.values()), "recent": list(self._results),
            "goal": 9 if self._mode == "scrimcomp2v2" else 13,
            "open": early and self._map_phase == "live",
        }

    def alive(self) -> tuple[int, int] | None:
        """Живые с обеих сторон. CS2 присылает их только наблюдателю, игроку — никогда."""
        return self._alive

    def tick(self, now: float) -> None:
        while self._pending and self._pending[0].due <= now:
            self._gsi_first.append(now)
            kill = self._pending.pop(0).kill
            self._log_trust -= self._log_trust > 0  # ждали строку лога и не дождались
            if not kill.headshot:
                self._body.append(now)
            self._emit_kill(kill, now)
        self._gsi_first = [t for t in self._gsi_first if now - t < CREDIT_TTL]
        self._body = [t for t in self._body if now - t < CREDIT_TTL]
        while self._deferred and self._deferred[0][0] <= now:
            self._deferred.pop(0)[1]()

    def _flush(self, now: float) -> None:
        for item in self._pending:
            item.due = now
        self._deferred = [(now, fn) for _, fn in self._deferred]
        self.tick(now)

    # ---------- GSI ----------
    def on_gsi(self, payload: dict, now: float) -> None:
        self.tick(now)
        map_ = payload.get("map")
        if not isinstance(map_, dict):
            if self.map_name:  # вышли в меню
                self._flush(now)
                self.map_name = ""
                self._reset_match()
                self._emit(MatchMode())
            return

        phase = map_.get("phase")
        scores = sum(_int(_dict(map_.get(k)).get("score"), 0) for k in ("team_ct", "team_t"))
        if (
            map_.get("name") != self.map_name
            or (self._map_phase == "gameover" and phase != "gameover")
            or scores < self._scores
        ):
            self._flush(now)
            self._reset_match()
            self.map_name = str(map_.get("name") or "?")
        self._scores = scores
        self._score = {side: _int(_dict(map_.get(f"team_{side.lower()}")).get("score"), 0) for side in ("CT", "T")}
        self._mode = str(map_.get("mode") or "")
        mode = MatchMode(self._reward_kind(), self._mode in COMPETITIVE, self._team_size() if self._is_round_mode() else 0,
                         self.map_name, self._mode)
        if mode != self._sent_mode:
            self._sent_mode = mode
            self._emit(mode)

        provider, player = _dict(payload.get("provider")), _dict(payload.get("player"))
        steamid = str(provider.get("steamid") or "")
        # После смерти GSI присылает данные того, за кем наблюдаем. Чужое не засчитываем.
        is_own = bool(steamid) and player.get("steamid") == steamid
        first = self._map_phase is None
        if (seen := (self.map_name, self._mode, phase, is_own)) != self._logged and is_own or self._logged is None:
            self._logged = seen  # по этой строке в app.log видно, почему карта не оплачивается
            log.info("Карта %s, режим %s, фаза %s, награды: %s, данные свои: %s", self.map_name, self._mode or "?", phase,
                     mode.kind, "да" if is_own else "нет")
        # Статистика до смены фазы: убийство последнего раунда должно попасть в свой раунд.
        previous_phase, self._map_phase = self._map_phase, phase
        if is_own:
            self.steamid = steamid
            self.name = str(player.get("name") or self.name)
            if player.get("team") in ("CT", "T"):
                self._team = player["team"]
            self._update_own(player, now)
        elif player.get("team") == self._team and player.get("steamid") and isinstance(player.get("match_stats"), dict):
            # ПРИБЛИЖЕНИЕ: во время игры GSI отдаёт только свою статистику. Чужую видно, пока смотрим
            # за тиммейтом после смерти, поэтому помним последнее, что увидели у каждого.
            self._mates[str(player["steamid"])] = {"name": str(player.get("name") or "?"), **_line(player["match_stats"])}
        self._away = not is_own
        sides = {"CT": [], "T": []}
        for one in _dict(payload.get("allplayers")).values():
            if isinstance(one, dict) and one.get("team") in sides:
                sides[one["team"]].append((_int(_dict(one.get("state")).get("health"), 0) or 0) > 0)
        ours = self._team or "CT"
        theirs = "T" if ours == "CT" else "CT"
        self._alive = (sum(sides[ours]), sum(sides[theirs])) if sides["CT"] and sides["T"] else None

        self._update_round(_dict(payload.get("round")), first, now)
        if phase == "gameover" and previous_phase not in (None, "gameover"):
            ct = _int(_dict(map_.get("team_ct")).get("score"), 0)
            t = _int(_dict(map_.get("team_t")).get("score"), 0)
            mine, other = (ct, t) if self._team == "CT" else (t, ct)
            if self._team and mine != other:
                result = MatchWin(mine, other) if mine > other else MatchLoss(mine, other)
                self._deferred.append((now + ROUND_END_DELAY, lambda: self._emit(result)))
        if previous_phase == "warmup" and phase != "warmup":
            self._start_round(now)

    def _update_own(self, player: dict, now: float) -> None:
        state, stats = _dict(player.get("state")), _dict(player.get("match_stats"))
        if not state:
            return
        per_round = _int(stats.get("kills")) is None
        cur = _Own(
            kills=_int(state.get("round_kills"), 0) if per_round else stats["kills"],
            kills_are_per_round=per_round,
            deaths=_int(stats.get("deaths"), 0),
            assists=_int(stats.get("assists"), 0),
            mvps=_int(stats.get("mvps"), 0),
            score=_int(stats.get("score"), 0),
            round_kills=_int(state.get("round_kills"), 0),
            round_hs=_int(state.get("round_killhs"), 0),
            hp=_int(state.get("health"), 0),
            money=_int(state.get("money")),
            flashed=_int(state.get("flashed"), 0),
            smoked=_int(state.get("smoked"), 0),
            weapons={
                str(w["name"]): w for w in _dict(player.get("weapons")).values()
                if isinstance(w, dict) and w.get("name")
            },
            seen_at=now,
        )
        prev, self._own = self._own, cur
        self._table = _line(stats)
        if prev is None or prev.kills_are_per_round != per_round:
            # Первый пакет — точка отсчёта: сделанное до запуска не оплачиваем.
            self._emit(RoundStart(_int(state.get("round_kills"), 0), self._is_round_mode()))
            return

        shots = self._update_weapons(prev, cur, now)
        new_kills = cur.kills - prev.kills if cur.kills >= prev.kills else (cur.kills if per_round else 0)
        if self._is_workshop() and not per_round:
            # На тренировочной карте табло может стоять на месте, тогда выручает счётчик раунда.
            # Берём тот, что ушёл дальше: одно убийство в обоих счётчиках дважды не засчитается.
            before = max(self._bot_kills)
            self._bot_kills[0] += new_kills
            self._bot_kills[1] += cur.round_kills - prev.round_kills if cur.round_kills >= prev.round_kills else cur.round_kills
            new_kills = max(self._bot_kills) - before
        new_hs = cur.round_hs - prev.round_hs if cur.round_hs >= prev.round_hs else cur.round_hs
        if self._active():
            self._add_gsi_kills(prev, cur, new_kills, new_hs, shots, now)
            if cur.deaths > prev.deaths:
                self._emit(Death())
            if cur.mvps > prev.mvps:
                self._emit(Mvp())
            self._check_score_bonus(prev, cur, new_kills, now)

    def _update_weapons(self, prev: _Own, cur: _Own, now: float) -> int:
        """Запоминает выстрелы и броски. Возвращает число патронов, выпущенных с прошлого пакета."""
        shots = 0
        for name, weapon in cur.weapons.items():
            before = _int(_dict(prev.weapons.get(name)).get("ammo_clip"))
            after = _int(weapon.get("ammo_clip"))
            if before is not None and after is not None and after < before:
                self._last_fire = (normalize_weapon(name), now)
                shots = before - after
        if cur.hp > 0:
            for name, weapon in prev.weapons.items():
                if name in cur.weapons or weapon.get("state") != "active":
                    continue
                if name in ("weapon_molotov", "weapon_incgrenade"):
                    self._molotov_at = now
                elif name == "weapon_hegrenade":
                    self._he_at = now
                elif name == "weapon_c4":
                    self._c4_at = now
        return shots

    def _infer_weapon(self, headshot: bool, prev: _Own, now: float) -> str:
        """GSI не сообщает оружие убийства, поэтому восстанавливаем его.

        ПРИБЛИЖЕНИЕ: недавний выстрел -> брошенная граната -> предмет в руках.
        Если игрок стреляет, пока враг догорает в его молотове, возможна ошибка.
        """
        if self._away or prev.hp <= 0:  # убийство после смерти: считаем от последних секунд жизни
            now = prev.seen_at
        if now - self._last_fire[1] <= FIRE_WINDOW:
            return self._last_fire[0]
        if not headshot:
            if now - self._he_at <= HE_WINDOW:
                return "hegrenade"
            if now - self._molotov_at <= MOLOTOV_WINDOW:
                return "inferno"
        active = next((n for n, w in self._own.weapons.items() if w.get("state") == "active"), "")
        return normalize_weapon(active)

    def _add_gsi_kills(self, prev: _Own, cur: _Own, count: int, headshots: int, shots: int, now: float) -> None:
        cfg = self._config.section("tracking")
        if count <= 0:
            if headshots:  # счётчик хедшотов пришёл отдельным пакетом
                for item in [p for p in self._pending if not p.kill.headshot][:headshots]:
                    item.kill.headshot = True
                    headshots -= 1
                body = [t for t in self._body if now - t <= LATE_HEADSHOT]
                self._body = body[headshots:]
                for _ in body[:headshots]:
                    self._emit(Headshot())
            return
        # Ждём лог, только если он действительно приносит убийства. Иначе кредиты появляются сразу.
        hold = cfg["kill_merge_ms"] / 1000 if self.log_online and self._log_trust > 0 else 0
        for index in range(count):
            headshot = index < headshots
            if self._log_first:  # уже засчитано по логу
                self._log_first -= 1
                continue
            flags = self._sense_flags(prev, cur)
            # ПРИБЛИЖЕНИЕ для «Прострела»: GSI не знает о пробитии стен, но два убийства
            # одним патроном означают, что пуля прошла сквозь первого врага.
            if count >= 2 and shots == 1:
                flags.add("penetrated")
            # Деньги до убийства: в этом же пакете может быть награда за фраг.
            kill = Kill(self._infer_weapon(headshot, prev, now), headshot, flags, money=prev.money)
            self._pending.append(_PendingKill(kill, now + hold))
        self.tick(now)

    def _sense_flags(self, prev: _Own, cur: _Own) -> set[str]:
        cfg = self._config.section("tracking")
        flags = set()
        # Ослепление игрока GSI сообщает напрямую (0..255).
        if max(prev.flashed, cur.flashed) >= cfg["blind_threshold"]:
            flags.add("blind")
        # ПРИБЛИЖЕНИЕ для «Сквозь дым»: GSI знает лишь, что сам игрок стоит в дыму.
        # Стрельбу через дым на расстоянии видно только по флагу throughsmoke в логе.
        if max(prev.smoked, cur.smoked) >= cfg["smoke_threshold"]:
            flags.add("smoke")
        return flags

    def _check_score_bonus(self, prev: _Own, cur: _Own, new_kills: int, now: float) -> None:
        """Для дефьюза: рост score, не объяснённый убийствами и ассистами."""
        extra = cur.score - prev.score - (cur.assists - prev.assists)
        if new_kills == 0 and extra > 0:
            self._score_bonus = (now, extra)
            self._try_gsi_defuse()

    def _update_round(self, round_: dict, first: bool, now: float) -> None:
        phase, bomb = round_.get("phase"), round_.get("bomb")
        old_phase, self._round_phase = self._round_phase, phase
        old_bomb, self._bomb = self._bomb, bomb
        if phase == "live" and old_phase != "live" and not first:
            self._live_at = now
        if first or not self._active():
            self._round.ended = phase == "over"
            return
        if (phase == "freezetime" and old_phase != "freezetime") or (old_phase == "over" and phase == "live"):
            self._start_round(now)

        if bomb == "planted" and old_bomb != "planted":
            # ПРИБЛИЖЕНИЕ: GSI не называет того, кто поставил бомбу. Засчитываем, если C4
            # была у нас в руках и пропала из инвентаря прямо перед установкой.
            if self._team == "T" and now - self._c4_at <= PLANT_WINDOW:
                self._plant()
        if bomb == "defused" and old_bomb != "defused":
            self._defused_at = now
            self._try_gsi_defuse()

        if phase == "over" and old_phase != "over" and not self._round.ended:
            self._round.ended = True
            won = bool(self._team) and round_.get("win_team") == self._team
            hp = self._own.hp if self._own and now - self._own.seen_at < 1 else 0
            self._deferred.append((now + ROUND_END_DELAY, lambda: self._finish_round(won, hp, now)))

    def _start_round(self, now: float) -> None:
        if self._round_started_at == now:  # конец разминки и freezetime в одном пакете
            return
        self._round_started_at = now
        self._flush(now)
        self._round = _Round()
        self._defused_at = self._c4_at = -1e9
        self._score_bonus = (-1e9, 0)
        self._emit(RoundStart(0, self._is_round_mode(), fresh=True))

    def _finish_round(self, won: bool, hp: int, ended_at: float) -> None:
        self._results.append(won)
        self._emit(RoundEnd(won, hp))
        if won and self._is_round_mode():
            if self._round.deaths:
                versus, approx = self._clutch_from_log(), False
            else:
                versus, approx = self._clutch_from_gsi(hp, ended_at), True
            if versus >= 2:
                self._emit(Clutch(min(versus, 5), approx))

    # ---------- бомба ----------
    def _plant(self) -> None:
        if not self._round.planted:
            self._round.planted = True
            self._emit(Plant())

    def _defuse(self, ninja: bool) -> None:
        if not self._round.defused:
            self._round.defused = True
            self._emit(Defuse(ninja))

    def _try_gsi_defuse(self) -> None:
        """ПРИБЛИЖЕНИЕ: GSI сообщает, что бомба обезврежена, но не говорит кем.

        CS2 начисляет сапёру очки счёта: contributionscore_bomb_defuse_major = 3, если жив
        хотя бы один враг, и ..._minor = 1, если враги уже мертвы. По ним узнаём и своего
        сапёра, и ниндзя-дефьюз. Если Valve изменит эти cvar, поправьте порог здесь.
        """
        at, bonus = self._score_bonus
        before, after = DEFUSE_WINDOW
        if self._team == "CT" and self._own and self._own.hp > 0 and -before <= at - self._defused_at <= after:
            self._defuse(ninja=bonus >= 3)

    # ---------- лог ----------
    def on_log(self, event: LogKill | LogAction | LogStatus, now: float) -> None:
        self.tick(now)
        if isinstance(event, LogStatus):
            self.log_online = event.online
            return
        if not self.map_name or not self._active():
            return
        if isinstance(event, LogAction):
            if self._is_me(event.player):
                if event.action == "plant":
                    self._plant()
                else:
                    alive = self._alive_enemies()
                    self._defuse(ninja=alive is not None and alive > 0)
            return

        self.log_killfeed = True
        self._log_trust = LOG_TRUST
        self._round.deaths.append((
            event.attacker.name, event.attacker.team, event.victim.name, event.victim.team,
        ))
        if self._own is None or not self._is_me(event.attacker) or self._is_me(event.victim):
            return
        if event.attacker.team and event.attacker.team == event.victim.team:
            return  # тимкилл
        kill = Kill(
            normalize_weapon(event.weapon), event.headshot, set(event.flags), event.rich,
            self._own.money, event.victim.name,
        )
        if self._pending:
            guessed = self._pending.pop(0).kill
            kill.money = guessed.money
            if not event.rich:  # короткая строка модификаторов не содержит
                kill.headshot, kill.flags = guessed.headshot or kill.headshot, guessed.flags
            self._emit_kill(kill, now)
        elif self._gsi_first:  # лог опоздал, убийство уже засчитано
            self._gsi_first.pop(0)
            if event.headshot and self._body:  # лог знает о хедшоте точно
                self._body.pop(0)
                self._emit(Headshot())
        else:
            self._log_first += 1
            if not event.rich:
                kill.flags |= self._sense_flags(self._own, self._own)
            self._emit_kill(kill, now)

    def _emit_kill(self, kill: Kill, now: float) -> None:
        self._round.kill_times.append(now)
        self._emit(kill)

    def _is_me(self, player) -> bool:
        if player.steamid and self.steamid:
            return player.steamid == self.steamid
        return bool(self.name) and player.name == self.name

    # ---------- живые игроки и клатчи ----------
    def _sides(self) -> list[str]:
        """Сторона каждого погибшего в раунде: me / ally / enemy / ? (неизвестно)."""
        relation = self._relation
        relation[self.name] = "ally"
        for attacker, a_team, victim, v_team in self._round.deaths:
            for name, team in ((attacker, a_team), (victim, v_team)):
                if team and self._team and name != self.name:
                    relation[name] = "ally" if team == self._team else "enemy"
        # В коротком формате команд нет: считаем, что убийца и жертва из разных команд,
        # и распространяем известные стороны по цепочке.
        opposite = {"ally": "enemy", "enemy": "ally"}
        changed = True
        while changed:
            changed = False
            for attacker, _, victim, _ in self._round.deaths:
                if attacker == victim:
                    continue
                for known, unknown in ((attacker, victim), (victim, attacker)):
                    if known in relation and unknown not in relation:
                        relation[unknown] = opposite[relation[known]]
                        changed = True
        return ["me" if v == self.name else relation.get(v, "?") for _, _, v, _ in self._round.deaths]

    def _team_size(self) -> int:
        # ОГРАНИЧЕНИЕ: GSI не сообщает размер команд, поэтому берём его по режиму.
        # Если тиммейт вышел из матча, клатч по логу может не определиться.
        sizes = self._config.section("tracking")["team_size"]
        return sizes.get(self._mode, sizes["default"])

    def _alive_enemies(self) -> int | None:
        if not self._round.deaths:
            return None
        sides = self._sides()
        return None if "?" in sides else max(0, self._team_size() - sides.count("enemy"))

    def _clutch_from_log(self) -> int:
        allies, enemies = self._team_size() - 1, self._team_size()
        for side in self._sides():
            if side == "?" or side == "me":
                return 0  # данных не хватает либо погибли раньше, чем остались одни
            if side == "ally":
                allies -= 1
            else:
                enemies -= 1
            if allies <= 0:
                return max(enemies, 0)
        return 0

    def _clutch_from_gsi(self, hp: int, ended_at: float) -> int:
        """ПРИБЛИЖЕНИЕ: без киллфида в логе число живых узнать нельзя.

        Засчитываем «клатч», если игрок выжил, выиграл раунд, его убийство закончило раунд
        и он сделал не меньше N убийств подряд за окно времени. Отключается в config.json.
        """
        cfg = self._config.section("tracking")
        times = self._round.kill_times
        if not cfg["clutch_fallback"] or hp <= 0 or not times or ended_at - times[-1] > 2.5:
            return 0
        count = sum(ended_at - t <= cfg["clutch_fallback_window_sec"] for t in times)
        return count if count >= cfg["clutch_fallback_min_kills"] else 0
