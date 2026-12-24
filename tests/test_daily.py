"""Дневная цель на TRAINING.01."""
from collections import Counter

import pytest

from cs2grind.casino import Casino, CasinoError
from cs2grind.config import Config
from cs2grind.daily import Daily, is_daily_map
from cs2grind.events import Kill, MatchMode
from cs2grind.rules import Rules
from cs2grind.settings import SettingError, validate
from cs2grind.storage import Store

from test_game import Game


class Day:
    def __init__(self, goal=5):
        self.config, self.store, self.out, self.today = Config(), Store(":memory:"), [], 1
        self.config.set(["daily", "goal"], goal)
        self.rules = Rules(self.config, self.store, self.out.append)
        self.daily = self.rules.daily = Daily(self.config, self.store, lambda: self.today)
        self.enter("workshop/3604696412/training")

    def enter(self, name, kind="workshop"):
        self.rules.handle(MatchMode(kind, False, 0, name))

    def kill(self, count=1):
        before = self.store.stat("balance")
        for _ in range(count):
            self.rules.handle(Kill("ak47"))
        return round(self.store.stat("balance") - before, 1)


def test_only_this_map():
    maps = Config().section("daily")["maps"]
    assert all(is_daily_map(name, maps) for name in ("training", "workshop/3604696412/training", "Training", "workshop/3604696412/new_name"))
    assert not any(is_daily_map(name, maps) for name in ("aim_botz", "workshop/1/training_aim", "de_training", ""))
    day = Day()
    day.enter("aim_botz")
    assert day.kill(10) == 1 and day.daily.view()["kills"] == 0


def test_double_until_the_goal_then_usual():
    day = Day()
    assert day.kill(5) == 1.0  # 5 × 0,2
    assert [e["label"] for e in day.out if e["type"] == "notice"] == ["Цель на день набрана"]
    assert day.kill(5) == 0.5
    assert day.daily.view()["ready"] == 1


def test_full_thousand():
    assert Day(1000).kill(1001) == 200.1


def test_boost_pays_half_more_until_midnight():
    day = Day()
    with pytest.raises(CasinoError):
        day.daily.boost()
    day.kill(5)
    day.daily.boost()
    assert day.kill(1) == 0.1 and day.kill(1) == 0.2 and day.kill(98) == 14.7
    with pytest.raises(CasinoError):
        day.daily.spin()  # выбрали надбавку, колеса уже нет
    day.today = 2
    assert day.kill(5) == 1.0 and day.kill(2) == 0.2


def test_prize_waits_for_tomorrow_and_is_given_once_a_day():
    day = Day()
    day.kill(20)
    assert day.daily.view()["ready"] == 1
    day.today = 2
    assert day.daily.view()["ready"] == 1 and day.daily.view()["kills"] == 0
    day.kill(5)
    assert day.daily.view()["ready"] == 2


def test_wheel_gives_a_free_case_once():
    day = Day()
    casino = Casino(day.config, day.store)
    day.kill(5)
    name = day.daily.spin()["name"]
    with pytest.raises(CasinoError):
        day.daily.spin()
    before = day.store.stat("balance")
    answer = casino.open_free(name, day.daily.use_free)
    assert answer["item"]["name"] == name
    assert day.store.stat("balance") == pytest.approx(before + answer["result"]["wins"][0]["value"])
    with pytest.raises(CasinoError):
        casino.open_free(name, day.daily.use_free)


def test_renamed_case_still_opens():
    day = Day()
    casino = Casino(day.config, day.store)
    for case in day.store.cases():
        with day.store.transaction():
            day.store.delete_case(case["id"])
    day.kill(5)
    name = day.daily.spin()["name"]
    assert casino.open_free(name, day.daily.use_free)["item"]["name"] == name


def test_wheel_chances():
    day = Day()
    share = Counter()
    for sector in day.daily.sectors():
        share[sector["name"]] += sector["share"]
    assert {k: round(v, 6) for k, v in share.items()} == {"Орёл или решка": 0.4, "Полевой запас": 0.4, "Всё или ничего": 0.2}
    seen = Counter()
    for _ in range(3000):
        with day.store.transaction():
            state = day.daily._state()
            day.store.save_game("daily", {**state, "ready": 1, "free": []})
        spin = day.daily.spin()
        seen[spin["name"]] += 1
        assert spin["ease"]["kind"] == "smooth"
    assert abs(seen["Всё или ничего"] / 3000 - 0.2) < 0.04 and abs(seen["Полевой запас"] / 3000 - 0.4) < 0.05


def test_game_packets_reach_the_goal():
    game = Game(mode="custom")
    game.p["map"].update(name="training", phase="warmup")
    game.send()
    before = game.store.stat("balance")
    game.p["player"]["match_stats"]["kills"] += 3
    game.p["player"]["state"]["round_kills"] += 3
    game.send()
    assert game.store.stat("balance") - before == pytest.approx(0.6)
    assert game.rules.daily.view()["kills"] == 3


def test_settings():
    assert validate("daily.boost", 1.5)[1] == 1.5
    for path, bad in (("daily.goal", 0), ("daily.factor", 0.5), ("daily.maps", [1, 2]), ("daily.cases", [1, 2, 3])):
        with pytest.raises(SettingError):
            validate(path, bad)
