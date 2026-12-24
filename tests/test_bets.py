"""Ставка на раунд, бесплатные прокруты, движение колёс."""
import copy
import time

import pytest

from cs2grind import motion
from cs2grind.bets import LAYOUT, PRIZES, Bets, forecast
from cs2grind.casino import Casino, CasinoError
from cs2grind.config import Config
from cs2grind.events import Clutch, Kill, MatchMode, RoundEnd, RoundStart
from cs2grind.storage import Store

ME = "76561198000000001"


def player(kills=0, deaths=0, assists=0, mvps=0):
    return {"name": "x", "kills": kills, "deaths": deaths, "assists": assists, "mvps": mvps}


def match(us=0, them=0, me=None, mates=(), recent=(), open=True):
    return {"map": "de_dust2", "us": us, "them": them, "me": me or player(), "mates": list(mates), "recent": list(recent), "open": open}


@pytest.fixture
def table():
    class Table:
        def __init__(self):
            self.config, self.store, self.out = Config(), Store(":memory:"), []
            self.match, self.pause = match(), False
            with self.store.transaction():
                self.store.add_credits(10_000, "старт")
            self.bets = self.new()
            self.bets.on_fact(MatchMode("match", True, 5))

        def new(self):
            return Bets(self.config, self.store, self.out.append, lambda: self.match, lambda: self.pause)

        @property
        def balance(self):
            return self.store.stat("balance")

        def spins(self):
            return [e["spin"] for e in self.out if e["type"] == "bonus_spin"]
    return Table()


# ---------- коэффициент ----------
def test_even_match_is_even_and_everything_counts():
    assert forecast(match())["chance"] == 0.5
    better = [match(us=6, them=3), match(recent=[True] * 5), match(me=player(20, 5)), match(mates=[player(18, 6)] * 4)]
    worse = [match(us=3, them=6), match(recent=[False] * 5), match(mates=[player(3, 15)] * 4)]
    assert all(forecast(m)["chance"] > 0.52 for m in better) and all(forecast(m)["chance"] < 0.48 for m in worse)


def test_playing_badly_does_not_raise_the_odds():
    assert forecast(match(me=player(0, 20)))["chance"] == 0.5


def test_margin_is_always_taken(table):
    for us in range(13):
        for them in range(13):
            table.match = match(us, them)
            odds = table.bets.odds()
            assert odds["coef"] * odds["chance"] <= 0.8 + 1e-9 and odds["coef"] <= 3
            assert odds["open"] == (odds["coef"] >= 1.05)
    table.match = match(12, 0, player(40, 3), [player(20, 5)] * 4, [True] * 5)  # боты
    assert "лёгкий" in table.bets.odds()["reason"]


# ---------- ставка ----------
def test_bet_is_settled_by_the_round(table):
    table.bets.place(100)
    assert table.balance == 9900
    with pytest.raises(CasinoError):
        table.bets.place(100)
    table.bets.on_fact(RoundEnd(True, 50))
    assert table.balance == 10_060 and table.store.game("bet") is None
    table.bets.on_fact(RoundStart(fresh=True))
    table.bets.place(100)
    table.bets.on_fact(RoundEnd(False))
    assert table.balance == 9960
    assert [d["win"] for d in table.store.drops()] == [0, 160]


@pytest.mark.parametrize("break_it", ["leave", "restart"])
def test_leaving_burns_the_bet(table, break_it):
    table.bets.place(100)
    if break_it == "leave":
        table.bets.on_fact(MatchMode())
    else:
        table.new()
    assert table.balance == 9900 and table.store.game("bet") is None


def test_lost_round_result_returns_the_bet(table):
    table.bets.place(100)
    table.bets.on_fact(RoundStart(fresh=True))
    assert table.balance == 10_000


def test_bet_is_closed_when_it_should_be(table):
    for bad in (5, 501, "10", None, True):
        if bad is not None:
            with pytest.raises(CasinoError):
                table.bets.place(bad)
    for change in ({"match": match(open=False)}, {"match": None}, {"match": match(), "pause": True}):
        for key, value in change.items():
            setattr(table, key, value)
        with pytest.raises(CasinoError):
            table.bets.place(50)
        table.bets.place_by_key()
        assert table.out[-1]["type"] == "notice"
    assert table.balance == 10_000


def test_match_profit_is_limited(table):
    for _ in range(10):
        if not table.bets.odds()["open"]:
            break
        table.bets.place(500)
        table.bets.on_fact(RoundEnd(True, 1))
    assert table.balance == 11_000 and "Предел" in table.bets.odds()["reason"]
    table.bets.on_fact(MatchMode("match", True, 5))
    assert table.bets.odds()["open"]


# ---------- бесплатные прокруты ----------
def test_prize_table_is_fair():
    assert sum(p[1] for p in PRIZES) == 100 and sum(p[0] * p[1] for p in PRIZES) == pytest.approx(100)
    assert [LAYOUT.count(i) for i in range(len(PRIZES))] == [p[2] for p in PRIZES]


def test_wheel_average_and_difficulty(table):
    average = lambda: sum(s["share"] * s["win"] for s in table.bets.wheel(100)[0])
    assert average() == pytest.approx(80, abs=0.1)
    table.match = match(1, 11)
    hard = average()
    table.match = match(11, 1)
    assert average() < 60 < 80 < hard


def test_ace_spins_after_the_round(table):
    table.bets.on_fact(RoundStart(fresh=True))
    for _ in range(5):
        table.bets.on_fact(Kill("ak47"))
    assert not table.spins()  # бой ещё идёт
    table.bets.on_fact(RoundEnd(True, 20))
    table.bets.on_fact(Clutch(3))
    first, second = table.spins()
    assert (first["label"], second["label"]) == ("Эйс", "Клатч 1v3")
    assert second["started"] >= first["started"] + first["seconds"]
    paid = sum(s["sectors"][s["index"]]["win"] for s in (first, second))
    assert table.balance == pytest.approx(10_000 + paid) and table.store.shown_balance() == 10_000


def test_spins_are_limited_and_only_in_matches(table):
    for _ in range(6):
        table.bets.on_fact(Clutch(2))
    assert len(table.spins()) == 3
    for mode in (MatchMode("deathmatch"), MatchMode("workshop"), MatchMode("match", False, 10)):
        table.bets.on_fact(mode)
        table.bets.on_fact(Clutch(5))
    table.bets.on_fact(MatchMode("match", True, 5))
    table.pause = True
    table.bets.on_fact(Clutch(5))
    assert len(table.spins()) == 3


# ---------- движение ----------
@pytest.mark.parametrize("kind", motion.FINISHES)
def test_every_finish_lands_exactly(kind):
    ease = motion.draw(kind)
    path = [motion.travelled(i / 500, 9.37, ease) for i in range(501)]
    assert path[0] == 0 and path[-1] == pytest.approx(9.37)
    assert all(a <= b + 1e-9 for a, b in zip(path, path[1:]))
    assert max(b - a for a, b in zip(path, path[1:])) < 0.12  # без скачков


# ---------- весь путь от GSI ----------
def test_from_gsi_to_payout():
    from cs2grind.engine import Engine
    from cs2grind.server import create_app
    config, store = Config(), Store(":memory:")
    engine = Engine(config, store)
    web = create_app(engine, store, config).test_client()
    with store.transaction():
        store.add_credits(1000, "старт")
    p = {"provider": {"steamid": ME}, "map": {"name": "de_dust2", "mode": "competitive", "phase": "live", "team_ct": {"score": 4}, "team_t": {"score": 6}},
         "round": {"phase": "over"}, "player": {"steamid": ME, "name": "Me", "team": "CT", "state": {"health": 100, "round_kills": 0, "round_killhs": 0},
                                                "weapons": {}, "match_stats": {"kills": 9, "deaths": 8, "assists": 1, "mvps": 1, "score": 20}}}
    clock = [100.0]

    def send(**round_):
        if round_:
            p["round"] = round_
        clock[0] += 0.5
        engine.tracker.on_gsi(copy.deepcopy(p), clock[0])
    engine.match = lambda: engine.tracker.match_info(clock[0])
    web.application.config["ACTIONS"]["bet"].__self__._match = engine.match
    send(phase="over")
    assert not web.get("/api/bets").json["odds"]["open"]
    send(phase="freezetime")
    view = web.get("/api/bets").json
    assert view["odds"]["open"] and (view["match"]["us"], view["match"]["them"]) == (4, 6)
    send(phase="live")
    assert web.get("/api/bets").json["odds"]["open"]  # первые секунды раунда
    clock[0] += 6
    assert not web.get("/api/bets").json["odds"]["open"]
    clock[0] -= 6
    bet = web.post("/api/bets", json={"stake": 100}).json["bet"]
    # Умер, смотрю за тиммейтом: его статистика запоминается, чужая команда не считается.
    own = copy.deepcopy(p["player"])
    p["player"] = {"steamid": "2", "name": "Mate", "team": "CT", "match_stats": {"kills": 20, "deaths": 5}}
    send()
    p["player"] = {"steamid": "3", "name": "Enemy", "team": "T", "match_stats": {"kills": 20, "deaths": 5}}
    send()
    assert [m["name"] for m in web.get("/api/bets").json["match"]["mates"]] == ["Mate"]
    p["player"], p["map"]["team_ct"]["score"] = own, 5
    send(phase="over", win_team="CT")
    engine.tracker.tick(clock[0] + 3)
    # выигрыш ставки и обычные 40 кредитов за раунд
    assert store.stat("balance") == pytest.approx(1000 - 100 + bet["win"] + 40)
    assert web.get("/api/bets").json["match"]["recent"] == [True]


def test_insert_taken_by_another_key():
    assert Config(data={"version": 3, "hotkeys": {"upgrade": "Insert"}}).section("hotkeys")["bet"] == ""
    assert Config().section("hotkeys")["bet"] == "Insert"


def test_veils_add_up():
    store = Store(":memory:")
    with store.transaction():
        store.add_credits(100, "старт")
    store.veil(30, 5)
    store.veil(20, 5)
    assert store.shown_balance() == 50
    store._veils = [(time.time() - 1, 30)]
    assert store.shown_balance() == 100


def test_free_spin_waits_for_the_upgrade():
    config, store, out = Config(), Store(":memory:"), []
    bets = Bets(config, store, out.append, lambda: None, lambda: False)
    casino = Casino(config, store)
    with store.transaction():
        store.add_credits(1000, "старт")
    quick = casino.quick_upgrade()
    bets._free_spin("Эйс", "ace")
    spin = next(e["spin"] for e in out if e["type"] == "bonus_spin")
    assert spin["started"] >= quick["started"] + quick["seconds"] + 2  # на одном месте, поэтому по очереди
    with pytest.raises(CasinoError):
        casino.quick_upgrade()
