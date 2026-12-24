"""Колесо, аукцион и апгрейд по клавише."""
import time
from collections import Counter

import pytest

from cs2grind import fun as fun_module
from cs2grind.casino import Casino, CasinoError
from cs2grind.config import Config
from cs2grind.engine import Engine
from cs2grind.fun import Fun, FunError, shares
from cs2grind.rules import Rules
from cs2grind.server import create_app
from cs2grind.settings import SettingError, validate
from cs2grind.storage import NotEnoughCredits, Store


def lots(*sums):
    return [{"name": f"Лот {i}", "sum": s} for i, s in enumerate(sums, 1)]


@pytest.fixture
def make():
    made = []

    def build(store=None, **settings):
        config, store, out = Config(), store or Store(":memory:"), []
        config.update("fun", auto_next=False, **settings)
        made.append(Fun(config, store, out.append))
        made[-1].out = out
        return made[-1]
    yield build
    for item in made:
        item.close()


def stop(fun):
    fun._state["spin"]["started"] -= 1000  # прокрутка закончилась


def finish(fun):
    while True:
        fun.spin()
        stop(fun)
        if winner := fun._state["winner"]:
            return winner


def test_knockout_shares_keep_the_winning_chance():
    sample = [{"sum": s} for s in (50, 30, 15, 5)]

    def survive(group, target):  # точный перебор всех порядков вылета
        if len(group) == 1:
            return 1.0
        return sum(part * survive(group[:i] + group[i + 1:], target) for i, part in enumerate(shares(group, False, True)) if group[i] is not target)
    for lot in sample:
        assert survive(sample, lot) == pytest.approx(lot["sum"] / 100)
    assert sum(shares(sample, False, True)) == pytest.approx(1)


def test_wheel_follows_the_sums(make, monkeypatch):
    fun = make()
    fun.add(lots(75, 25, 0))
    assert len(fun.view()["sectors"]) == 2  # без суммы шансов нет
    count = Counter()
    for _ in range(2000):
        fun.spin()
        stop(fun)
        spin = fun._state["spin"]
        edge = sum(s["share"] for s in spin["sectors"][:spin["index"]])
        assert edge <= spin["roll"] <= edge + spin["sectors"][spin["index"]]["share"]
        count[spin["name"]] += 1
    assert 1380 < count["Лот 1"] < 1620 and not count["Лот 3"]


def test_knockout_runs_to_the_last_and_starts_again(make):
    fun = make(mode="knockout")
    fun.add(lots(5, 5, 5, 5))
    winner = finish(fun)
    assert [lot["name"] for lot in fun.view()["lots"] if not lot["out"]] == [winner]
    fun.spin()  # новая игра теми же лотами
    assert sum(lot["out"] for lot in fun.view()["lots"]) == 1


def test_race_and_removed_winner(make):
    race = make(mode="race", race_goal=3)
    race.add(lots(1, 1))
    winner = finish(race)
    assert next(lot["wins"] for lot in race.view()["lots"] if lot["name"] == winner) == 3
    single = make(remove_winner=True)
    single.add(lots(1, 1))
    finish(single)
    with pytest.raises(FunError):
        single.spin()


def test_series_goes_on_by_itself(make, monkeypatch):
    fun = make(mode="knockout")
    fun._config.update("fun", auto_next=True, pause=0)
    monkeypatch.setattr(fun_module.random, "uniform", lambda a, b: 0.02)
    fun.add(lots(1, 1, 1, 1))
    fun.spin()
    with pytest.raises(FunError):
        fun.spin()
    end = time.time() + 5
    while not fun.view()["winner"] and time.time() < end:
        time.sleep(0.02)
    assert fun.view()["winner"] and not fun.view()["auto"]
    assert sum(e["type"] == "fun_spin" for e in fun.out) == 3


def test_same_name_adds_up_and_bad_input_is_refused(make):
    fun = make()
    fun.add([{"name": "Dust II", "sum": 0.1}, {"name": " dust  ii ", "sum": 0.2}])
    assert [(lot["name"], lot["sum"]) for lot in fun.view()["lots"]] == [("Dust II", 0.3)]
    for bad in ([], "x", [{"name": ""}], [{"name": "a", "sum": -1}], [{"name": "a", "sum": float("nan")}], lots(*[1] * 201)):
        with pytest.raises(FunError):
            fun.add(bad)
    with pytest.raises(FunError):
        fun.edit(1, {"add": -5})
    assert fun.edit(1, {"add": 5})["lots"][0]["sum"] == 5.3


def test_timer_extends_when_the_leader_changes(make):
    fun = make(extend_below=30, extend_seconds=60)
    fun.add(lots(10, 5))
    fun.timer("start")
    fun.timer("add", -590)
    fun.edit(1, {"add": 1})  # лидер прежний
    assert fun.view()["timer"]["left"] < 11
    fun.edit(2, {"add": 50})
    assert 65 < fun.view()["timer"]["left"] < 71
    assert not fun.timer("pause")["timer"]["running"]


def test_time_up_can_spin(make):
    fun = make(spin_on_end=True)
    fun.add(lots(1, 1))
    fun.timer("start")
    fun.timer("add", -599.8)
    time.sleep(0.6)
    assert {"fun_time", "fun_spin"} <= {e["type"] for e in fun.out}


def test_lots_survive_restart_and_progress_reset(make):
    store = Store(":memory:")
    make(store).add(lots(3, 4))
    store.reset()
    assert len(make(store).view()["lots"]) == 2


# ---------- апгрейд по клавише ----------
def test_quick_upgrade_hides_the_win_until_the_end():
    config, store = Config(), Store(":memory:")
    with store.transaction():
        store.add_credits(100_000, "старт")
    config.update("quick", seconds=2, factor=1.1)
    casino, rules = Casino(config, store), Rules(config, store, lambda e: None)
    for _ in range(50):
        before, result = store.stat("balance"), casino.quick_upgrade()
        assert result["target"] == 110
        assert rules.snapshot()["balance"] == before - 100  # и выигрыш, и проигрыш выглядят одинаково
        with pytest.raises(CasinoError):
            casino.quick_upgrade()
        casino._quick_until, store._veils = 0, []
        assert rules.snapshot()["balance"] == before - 100 + result["win"]


def test_quick_upgrade_stakes():
    config, store = Config(), Store(":memory:")
    casino = Casino(config, store)
    with pytest.raises(NotEnoughCredits):
        casino.quick_upgrade()
    with store.transaction():
        store.add_credits(555.5, "старт")
    config.update("quick", stake_mode="percent", percent=10)
    assert casino.quick_upgrade()["stake"] == 55.5
    casino._quick_until = 0
    balance = store.stat("balance")
    config.update("quick", stake_mode="all")
    assert casino.quick_upgrade()["stake"] == balance


def test_hotkeys_are_checked():
    used = Config().section("hotkeys")
    assert validate("hotkeys.upgrade", "Ctrl+Shift+F5", used)[1] == "Ctrl+Shift+F5"
    assert validate("hotkeys.upgrade", "", used)[1] == "" and validate("hotkeys.wheel", "Page_Up", used)
    for bad in ("w", "F25", "F8", "f8", "Ctrl", "<f1>"):
        with pytest.raises(SettingError):
            validate("hotkeys.upgrade", bad, used)


def test_api_and_key_actions():
    config, store = Config(), Store(":memory:")
    engine = Engine(config, store)
    app = create_app(engine, store, config)
    web, bus = app.test_client(), engine.bus.subscribe()
    app.config["ACTIONS"]["upgrade"]()
    assert bus.get_nowait()["title"] == "Не хватает кредитов"
    app.config["ACTIONS"]["wheel"]()
    assert bus.get_nowait()["type"] == "notice"
    assert web.post("/api/fun/lots", json={"lots": lots(2, 3)}).status_code == 200
    assert web.patch("/api/fun/lots/1", json={"add": 4}).json["total"] == 9
    assert web.post("/api/fun/spin").json["spin"]["sectors"] and web.post("/api/fun/spin").status_code == 400
    assert web.post("/api/fun/nope").status_code == 404
    assert web.delete("/api/fun/lots/1").status_code == 200
    assert web.get("/api/stage").json["fun"]["lots"] and b"stage.js" in web.get("/stage").data
    assert web.post("/api/casino/quick").status_code == 402


# ---------- турнирная сетка ----------
@pytest.mark.parametrize("count, games", [(2, 1), (3, 2), (5, 4), (8, 7), (16, 15), (20, 15)])
def test_bracket_plays_to_the_champion(make, count, games):
    fun = make(mode="bracket")
    fun.add(lots(*range(1, count + 1)))
    winner = finish(fun)
    view = fun.view()
    played = [p for stage in view["bracket"] for p in stage["pairs"] if p["b"]]
    assert len(played) == games and all(p["win"] for p in played)
    final = view["bracket"][-1]
    assert final["title"] == "Финал" and final["pairs"][0][final["pairs"][0]["win"]] == winner
    fun.spin()  # новая сетка, а не продолжение старой
    assert len(fun.view()["bracket"]) <= 2


def test_bracket_pair_follows_the_sums(make):
    fun, won = make(mode="bracket"), 0
    fun.add(lots(80, 20))
    for _ in range(600):
        fun.spin()
        stop(fun)
        won += fun._state["winner"] == "Лот 1"
    assert 420 < won < 540
    assert len(fun._state["spin"]["sectors"]) == 12


def test_bracket_survives_edits(make):
    fun = make(mode="bracket")
    fun.add(lots(1, 1, 1, 1))
    fun.spin()
    stop(fun)
    fun.remove(1)
    assert fun.view()["bracket"] is None and not any(lot["out"] for lot in fun.view()["lots"])
    fun.spin()
    stop(fun)
    fun._config.update("fun", mode="classic")
    fun.spin()
    assert fun.view()["bracket"] is None and len(fun.view()["spin"]["sectors"]) == 3
