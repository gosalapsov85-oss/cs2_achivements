"""Сквозные сценарии: GSI + строки лога -> факты -> кредиты и достижения."""
import copy

import pytest

from cs2grind.config import Config
from cs2grind.events import Clutch, Death, Defuse, Kill, MatchLoss, MatchWin, Plant, RoundEnd, RoundStart
from cs2grind.logparser import LogStatus, parse_line
from cs2grind.rules import Rules
from cs2grind.storage import Store
from cs2grind.tracker import Tracker

ME = "76561197960265851"


def weapon(name, clip=None, state="active", type_="Rifle"):
    out = {"name": f"weapon_{name}", "type": type_, "state": state}
    return out if clip is None else {**out, "ammo_clip": clip}


class Game:
    def __init__(self, log=False, mode="competitive"):
        self.now, self.facts, self.published = 100.0, [], []
        self.config = Config()
        self.config.update("missions", enabled=False)  # случайность мешает точным суммам
        self.store = Store(":memory:")
        self.rules = Rules(self.config, self.store, self.published.append)
        self.tracker = Tracker(self.config, self._emit)
        if log:
            self.tracker.on_log(LogStatus(True), self.now)
        self.p = {
            "provider": {"steamid": ME},
            "map": {"name": "de_dust2", "mode": mode, "phase": "live",
                    "team_ct": {"score": 0}, "team_t": {"score": 0}},
            "round": {"phase": "freezetime"},
            "player": {
                "steamid": ME, "name": "Me", "team": "CT",
                "state": {"health": 100, "money": 5000, "flashed": 0, "smoked": 0,
                          "round_kills": 0, "round_killhs": 0},
                "weapons": {"weapon_0": weapon("ak47", 30)},
                "match_stats": {"kills": 0, "deaths": 0, "assists": 0, "mvps": 0, "score": 0},
            },
        }
        self.send()
        self.phase("live")

    def _emit(self, fact):
        self.facts.append(fact)
        self.rules.handle(fact)

    @property
    def state(self):
        return self.p["player"]["state"]

    @property
    def stats(self):
        return self.p["player"]["match_stats"]

    def send(self, dt=0.2):
        self.now += dt
        self.tracker.on_gsi(copy.deepcopy(self.p), self.now)

    def wait(self, dt=2.0):
        self.now += dt
        self.tracker.tick(self.now)

    def hold(self, *weapons):
        self.p["player"]["weapons"] = {f"weapon_{i}": w for i, w in enumerate(weapons)}

    def phase(self, phase, **extra):
        self.p["round"] = {"phase": phase, **extra}
        if phase == "freezetime":
            self.state.update(round_kills=0, round_killhs=0, health=100)
        self.send()

    def kill(self, n=1, hs=0, dt=0.5):
        self.stats["kills"] += n
        self.stats["score"] += 2 * n
        self.state["round_kills"] += n
        self.state["round_killhs"] += hs
        self.send(dt)

    def line(self, text):
        event = parse_line(text)
        assert event, text
        self.tracker.on_log(event, self.now)

    def end(self, win="CT"):
        self.phase("over", win_team=win)
        self.wait()

    def of(self, kind):
        return [f for f in self.facts if isinstance(f, kind)]

    def unlocked(self):
        return {a for a, tier in self.store.unlocked() if tier == 0}


def rich(attacker="Me", victim="Bob", weapon="ak47", flags="", a_team="CT", v_team="TERRORIST"):
    aid = "[U:1:123]" if attacker == "Me" else "BOT"
    tail = f" ({flags})" if flags else ""
    return f'"{attacker}<3><{aid}><{a_team}>" [1 2 3] killed "{victim}<4><BOT><{v_team}>" [1 2 3] with "{weapon}"{tail}'


def test_economy_of_a_headshot():
    g = Game()
    g.kill(hs=1)
    assert g.store.stat("balance") == 15 and g.store.stat("headshots") == 1


def test_ace_pays_table_amount_once():
    g = Game()
    for _ in range(5):
        g.kill()
    assert g.store.stat("aces") == 1
    # 5 убийств + 400 за эйс + бронза за первый эйс
    assert g.store.stat("balance") == 50 + 400 + 100


def test_cumulative_multikill_mode():
    g = Game()
    g.config.update("economy", multikill_mode="cumulative")
    for _ in range(3):
        g.kill()
    assert g.store.stat("balance") == 30 + 30 + 75


def test_kills_split_over_rounds_are_not_multikill():
    g = Game()
    g.kill()
    g.end()
    g.phase("freezetime")
    g.phase("live")
    g.kill()
    assert g.store.stat("balance") == 20 + 40


def test_start_mid_match_does_not_pay_for_the_past():
    g = Game()
    g.tracker._reset_match()
    g.tracker.map_name = ""
    g.stats["kills"], g.state["round_kills"] = 17, 2
    g.send()
    assert g.store.stat("kills") == 0
    g.kill()
    # третье убийство раунда: 2K было до запуска, доплата 75-30
    assert g.store.stat("balance") == 10 + 45


@pytest.mark.parametrize("log_first", [True, False])
def test_same_kill_from_both_sources_counts_once(log_first):
    g = Game(log=True)
    if log_first:
        g.line(rich(flags="headshot"))
        g.kill(hs=1)
    else:
        g.kill(hs=1)
        g.line(rich(flags="headshot"))
    g.wait()
    assert g.store.stat("kills") == 1 and g.store.stat("headshots") == 1


def test_late_log_line_does_not_double_count():
    g = Game(log=True)
    g.kill()
    g.wait(1)
    g.line(rich())
    g.wait()
    assert g.store.stat("kills") == 1


def test_credits_do_not_wait_for_a_silent_log():
    g = Game(log=True)
    g.kill()
    assert g.store.stat("kills") == 1  # сразу, без паузы
    g.wait(3)
    g.line(rich(attacker="Eve", victim="Joe"))  # лог заговорил: теперь его стоит ждать
    for expected in (1, 2, 3):
        g.kill()
        assert g.store.stat("kills") == expected
        g.wait(1)
    g.kill()  # три раза промолчал — больше не ждём
    assert g.store.stat("kills") == 5


def test_headshot_counter_in_a_separate_packet():
    g = Game()
    g.kill()
    g.state["round_killhs"] += 1
    g.send()
    assert g.store.stat("headshots") == 1 and g.store.stat("kills") == 1
    g = Game(log=True)
    g.kill()
    g.line(rich(flags="headshot"))  # тот же хедшот из лога
    g.state["round_killhs"] += 1
    g.send()
    assert g.store.stat("headshots") == 1 and g.store.stat("kills") == 1


def test_log_flags_reach_achievements():
    g = Game(log=True)
    g.line(rich(attacker="Eve", victim="Joe"))
    g.kill()
    g.line(rich(weapon="awp", flags="noscope throughsmoke attackerblind penetrated"))
    assert g.unlocked() == {"no_scope", "through_smoke", "blind_rage", "wallbang"}


def test_teamkill_suicide_and_foreign_kills_ignored():
    g = Game(log=True)
    g.line(rich(v_team="CT"))
    g.line(rich(victim="Me", v_team="CT"))
    g.line(rich(attacker="Eve", victim="Joe"))
    g.wait()
    assert g.store.stat("kills") == 0


def test_spectated_player_stats_are_not_ours():
    g = Game()
    g.state["health"] = 0
    g.stats["deaths"] = 1
    g.send()
    mine = copy.deepcopy(g.p["player"])
    g.p["player"].update(steamid="999", name="Mate")
    g.stats["kills"] = 25
    g.send()
    g.p["player"] = mine
    g.send()
    assert g.store.stat("kills") == 0 and len(g.of(Death)) == 1


def test_warmup_is_free_and_match_starts_clean():
    g = Game()
    g.p["map"]["phase"] = "warmup"
    g.send()
    g.kill(3)
    g.p["map"]["phase"] = "live"
    g.stats["kills"] = 0
    g.phase("freezetime")
    g.phase("live")
    g.kill()
    assert g.store.stat("balance") == 10


def test_molotov_double_kill_from_gsi_only():
    g = Game()
    g.hold(weapon("ak47", 30, "holstered"), weapon("molotov", type_="Grenade"))
    g.send()
    g.hold(weapon("ak47", 30))
    g.send()
    g.kill(dt=3)
    g.kill(dt=2)
    assert g.store.stat("molotov_kills") == 2 and "toasted" in g.unlocked()


def test_molotov_kill_after_own_death_with_log():
    g = Game(log=True)
    g.state["health"] = 0
    g.send()
    g.line(rich(weapon="inferno"))
    g.wait(20)
    g.end("T")
    g.kill()  # GSI узнаёт об этом убийстве только на новом раунде
    g.wait()
    assert g.store.stat("kills") == 1


def test_quick_switch_still_credits_awp_and_fallback_noscope():
    g = Game()
    for clip in (4, 3, 2):
        g.hold(weapon("awp", clip + 1), weapon("knife", state="holstered", type_="Knife"))
        g.send()
        g.hold(weapon("awp", clip, "holstered"), weapon("knife", type_="Knife"))
        g.send()
        g.kill()
    assert [k.weapon for k in g.of(Kill)] == ["awp"] * 3
    assert "no_scope" in g.unlocked() and g.store.stat("knife_kills") == 0


def test_three_awp_kills_are_not_noscope_when_log_has_flags():
    g = Game(log=True)
    for victim in "ABC":
        g.kill()
        g.line(rich(victim=victim, weapon="awp"))
    assert "no_scope" not in g.unlocked()


def test_knife_zeus_blind_smoke_and_eco():
    g = Game()
    g.hold(weapon("knife_karambit", type_="Knife"))
    g.send()
    g.kill()
    assert g.store.stat("knife_kills") == 1
    g.hold(weapon("taser", 1))
    g.send()
    g.hold(weapon("taser", 0))
    g.kill()
    assert g.store.stat("zeus_kills") == 1
    g.wait(5)
    g.hold(weapon("glock", 20, type_="Pistol"))
    g.state.update(money=1900, flashed=200)
    g.send()
    g.state.update(money=2200, flashed=100)  # награда за фраг не должна сорвать эко
    g.kill()
    assert {"blind_rage", "eco_terrorist"} <= g.unlocked()


def test_collateral_is_wallbang():
    g = Game()
    g.hold(weapon("awp", 5))
    g.send()
    g.hold(weapon("awp", 4))
    g.kill(2)
    assert "wallbang" in g.unlocked()


def test_john_wick_needs_consecutive_headshots():
    g = Game()
    for hs in (1, 1, 0, 1):
        g.kill(hs=hs)
    assert "john_wick" not in g.unlocked()
    g.end()
    g.phase("freezetime")
    g.phase("live")
    for _ in range(3):
        g.kill(hs=1)
    assert "john_wick" in g.unlocked()


def test_on_the_brink_and_dead_winner():
    g = Game()
    g.state["health"] = 0
    g.end()
    assert g.of(RoundEnd)[-1].won and "on_the_brink" not in g.unlocked()
    g.phase("freezetime")
    g.phase("live")
    g.state["health"] = 10
    g.end()
    assert "on_the_brink" in g.unlocked()


def test_plant_only_when_c4_left_our_hands():
    g = Game()
    g.p["player"]["team"] = "T"
    g.hold(weapon("c4", type_="C4"))
    g.send()
    g.hold(weapon("ak47", 30))
    g.send()
    g.phase("live", bomb="planted")
    assert len(g.of(Plant)) == 1
    other = Game()
    other.p["player"]["team"] = "T"
    other.phase("live", bomb="planted")
    assert not other.of(Plant)


@pytest.mark.parametrize("score,expected", [(0, []), (1, [False]), (3, [True])])
def test_defuse_by_score(score, expected):
    g = Game()
    g.phase("live", bomb="planted")
    g.stats["score"] += score
    g.phase("over", bomb="defused", win_team="CT")
    g.wait()
    assert [d.ninja for d in g.of(Defuse)] == expected


def test_match_win_paid_once_and_survives_leaving():
    g = Game()
    g.p["map"].update(phase="gameover", team_ct={"score": 13}, team_t={"score": 5})
    g.send()
    g.send()
    g.p.pop("map")
    g.send()
    assert len(g.of(MatchWin)) == 1


def test_clutch_1v3_from_rich_log():
    g = Game(log=True)
    for i in range(2):
        g.line(rich("Ally1", f"E{i}"))
    for i in range(1, 5):
        g.line(rich("E3", f"Ally{i}", a_team="TERRORIST", v_team="CT"))
    for i in (2, 3, 4):
        g.kill()
        g.line(rich("Me", f"E{i}"))
    g.end()
    assert g.of(Clutch) == [Clutch(3, False)]


def test_clutch_1v5_from_simple_log_resolves_sides_later():
    g = Game(log=True)
    for i in range(1, 5):  # стороны ещё неизвестны
        g.line(f"E1 killed Ally{i} with ak47.")
    for i in range(1, 6):
        g.kill()
        g.line(f"Me killed E{i} with ak47.")
    g.end()
    assert g.of(Clutch) == [Clutch(5, False)] and "lone_hero" in g.unlocked()


def test_no_clutch_when_teammates_alive_or_round_lost():
    g = Game(log=True)
    for i in range(5):
        g.kill()
        g.line(rich("Me", f"E{i}"))
    g.end()
    assert not g.of(Clutch)
    lost = Game()
    for _ in range(4):
        lost.kill()
    lost.end("T")
    assert not lost.of(Clutch)


def test_clutch_fallback_without_log():
    g = Game()
    for _ in range(3):
        g.kill()
    g.end()
    assert g.of(Clutch) == [Clutch(3, True)]
    g.config.update("tracking", clutch_fallback=False)
    g.phase("freezetime")
    g.phase("live")
    for _ in range(3):
        g.kill()
    g.end()
    assert len(g.of(Clutch)) == 1


def test_deathmatch_has_no_aces():
    g = Game(mode="deathmatch")
    for _ in range(6):
        g.kill(hs=1)
    assert g.store.stat("aces") == g.store.stat("kills") == 0 and g.store.stat("balance") == 9  # 1 + половина за хедшот
    assert g.rules.sides["deathmatch"]["kills"] == 6 and not g.unlocked()


def test_tiers_and_rares_fire_once_and_reset_works():
    g = Game()
    for _ in range(100):
        g.rules.handle(RoundStart())
        g.rules.handle(Kill("ak47", flags={"blind"}))
    cards = [e["id"] for e in g.published if e["type"] == "achievement"]
    assert sorted(cards) == ["blind_rage", "kills"]
    history = g.store.history(500)
    assert sum(h["amount"] for h in history) == g.store.stat("balance") == history[0]["balance"]
    g.rules.reset()
    assert g.rules.snapshot()["balance"] == 0 and not g.store.unlocked() and not g.store.history()


def test_failed_write_rolls_back_everything(monkeypatch):
    g = Game()
    monkeypatch.setattr(g.store, "unlock", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        g.rules.handle(Kill("ak47", flags={"blind"}))
    assert g.store.stat("balance") == 0 and not g.published and not g.rules.session


def test_progress_survives_restart(tmp_path):
    path = tmp_path / "p.db"
    store = Store(path)
    Rules(Config(), store, lambda e: None).handle(Kill("ak47", flags={"blind"}))
    store.close()
    published = []
    rules = Rules(Config(), Store(path), published.append)
    assert rules.snapshot()["balance"] == 10 + 2500
    rules.handle(Kill("ak47", flags={"blind"}))
    assert not [e for e in published if e["type"] == "achievement"]


def test_workshop_pays_a_tenth_and_has_its_own_kd():
    g = Game()
    g.kill()
    g.p["map"]["name"] = "workshop/123/aim_botz"
    g.stats["kills"] = 0
    g.send()
    for _ in range(3):
        g.kill(hs=1)
    assert g.store.stat("balance") == 10.3  # не 10.299999
    assert g.rules.session["kills"] == 1 and g.rules.sides["workshop"]["kills"] == 3
    assert g.store.stat("kills") == 1


def test_weapon_bonus_is_configurable():
    g = Game()
    g.config.set(["economy", "weapons", "m249"], 77)
    g.hold(weapon("m249", 100))
    g.send()
    g.hold(weapon("m249", 90))
    g.kill()
    assert g.store.stat("balance") == 87


def test_win_streak_grows_and_breaks():
    g = Game()
    for _ in range(3):
        g.rules.handle(MatchWin())
    assert g.store.stat("balance") == 3 * 150 + 50 + 100
    g.rules.handle(MatchLoss())
    g.rules.handle(MatchWin())
    assert g.store.stat("balance") == 4 * 150 + 150


def test_gsi_match_loss():
    g = Game()
    g.p["map"].update(phase="gameover", team_ct={"score": 5}, team_t={"score": 13})
    g.send()
    g.wait()
    assert len(g.of(MatchLoss)) == 1 and not g.of(MatchWin)


def mission_game(**spec):
    g = Game()
    base = {"id": "x", "title": "Тест", "metric": "kills", "scope": "round", "target": 2, "reward": 60, "enabled": True}
    g.config.update("missions", enabled=True, drop_chance=100, pool=[{**base, **spec}])
    g.end()
    g.phase("freezetime")
    g.phase("live")
    return g, g.store.stat("balance")


def test_round_mission_completes_once():
    g, before = mission_game()
    assert g.rules.mission.spec["id"] == "x"
    for _ in range(3):
        g.kill()
    # 3 убийства + 3K + задание
    assert g.store.stat("balance") - before == 30 + 75 + 60
    assert [e["state"] for e in g.published if e["type"] == "mission"] == ["new", "done"]


def test_round_mission_fails_but_match_mission_stays():
    for scope, states in (("round", ["new", "failed", "new"]), ("match", ["new"])):
        g, _ = mission_game(scope=scope)
        g.kill()
        g.end()
        g.phase("freezetime")
        assert [e["state"] for e in g.published if e["type"] == "mission"] == states


def test_missions_only_in_competitive():
    g = Game(mode="casual")
    g.config.update("missions", enabled=True, drop_chance=100)
    g.end()
    g.phase("freezetime")
    assert g.rules.mission is None


def test_disabled_achievement_is_not_given_but_stats_count():
    g = Game()
    g.config.set(["achievements", "disabled"], ["blind_rage", "aces"])
    for _ in range(5):
        g.rules.handle(Kill("ak47", flags={"blind"}))
    assert not g.store.unlocked() and g.store.stat("aces") == 1
    assert not next(r for r in g.rules.snapshot()["rare"] if r["id"] == "blind_rage")["enabled"]


@pytest.mark.parametrize("name, mode, phase", [
    ("aim_botz", "casual", "live"), ("aim_botz", "custom", "warmup"), ("workshop/3070244462/aim_botz", "casual", "warmup"),
    ("aim_botz", "deathmatch", "live"), ("de_training", "custom", "live"),
])
def test_training_maps_pay_for_every_kill(name, mode, phase):
    g = Game(mode=mode)
    g.p["map"].update(name=name, phase=phase)
    g.send()
    for _ in range(3):
        g.kill()
    g.wait()
    assert g.store.stat("balance") == 0.3
    assert g.rules.sides["workshop"]["kills"] == 3


def test_frozen_scoreboard_on_a_training_map():
    g = Game(mode="custom")
    g.p["map"]["name"] = "aim_botz"
    g.send()
    for i in range(1, 4):  # растёт только счётчик раунда
        g.state["round_kills"] = i
        g.send()
    g.stats["kills"] = 3  # табло догнало: второй раз не платим
    g.send()
    g.wait()
    assert g.store.stat("balance") == 0.3


def test_official_warmup_is_still_free():
    g = Game()
    g.p["map"]["phase"] = "warmup"
    g.send()
    g.kill()
    g.wait()
    assert g.store.stat("balance") == 0
