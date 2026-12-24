"""Шанс победы в матче."""
import pytest

from cs2grind.chance import MatchChance, match_chance, percent
from cs2grind.config import Config
from cs2grind.events import MatchWin
from cs2grind.settings import SettingError, validate


def match(us, them, map="de_mirage", goal=13):
    return {"us": us, "them": them, "map": map, "goal": goal}


@pytest.fixture
def live():
    config, out = Config(), []
    return MatchChance(config, out.append), config, out


@pytest.mark.parametrize("start", (0.01, 0.25, 0.5, 0.6, 0.99))
def test_start_is_the_chance_at_zero(start):
    assert match_chance(0, 0, start) == pytest.approx(start, abs=1e-6)


def test_score_moves_the_chance():
    assert match_chance(9, 9) == pytest.approx(0.5)
    assert match_chance(12, 11) == pytest.approx(0.75)
    assert match_chance(7, 5) == pytest.approx(1 - match_chance(5, 7))
    assert match_chance(4, 7, 0.6) > match_chance(4, 7, 0.4)
    assert match_chance(5, 3, goal=9) > match_chance(5, 3)


def test_finished_and_overtime():
    assert match_chance(13, 5) == match_chance(13, 11) == match_chance(16, 14) == match_chance(19, 17) == 1
    assert match_chance(8, 13) == match_chance(12, 16) == 0
    assert match_chance(12, 12) == match_chance(15, 15) == pytest.approx(0.5)
    assert 0.5 < match_chance(13, 12) < match_chance(15, 12) < 1
    assert percent(0.999) == 99 and percent(0.001) == 1 and percent(1.0) == 100


def test_speaks_once_after_a_round(live):
    chance, _, out = live
    for score in ((0, 0), (0, 0), (1, 0), (1, 0), (1, 1)):
        chance.look(match(*score))
    views = [e["view"] for e in out]
    assert [(v["before"], v["chance"], v["won"]) for v in views] == [(None, 50, None), (50, 58, True), (58, 50, False)]


def test_side_swap_is_not_a_round(live):
    chance, _, out = live
    for score in ((6, 5), (7, 5), (5, 7), (7, 5), (8, 5)):
        chance.look(match(*score))
    assert [(e["view"]["us"], e["view"]["them"]) for e in out] == [(6, 5), (7, 5), (8, 5)]


def test_joined_late_new_match_and_exit(live):
    chance, _, out = live
    for item in (match(5, 6), match(8, 6), match(0, 0), None, None):
        chance.look(item)
    assert [e["view"] and e["view"]["before"] for e in out] == [None] * 4 and len(out) == 4


def test_own_start_counts_and_returns_to_even(live):
    chance, config, out = live
    chance.look(match(0, 0))
    config.set(["chance", "start"], 60)
    chance.look(match(0, 0))
    assert out[-1]["view"]["chance"] == 60
    chance.look(match(13, 5))
    chance.on_fact(MatchWin())
    assert config.section("chance")["start"] == 50 and chance.view()["now"]["chance"] == 100
    count = len(out)
    chance.look(match(13, 5))
    assert len(out) == count


def test_settings():
    assert validate("chance.start", 60) == (["chance", "start"], 60)
    for path, bad in (("chance.start", 0), ("chance.start", 100), ("chance.place", "x"), ("chance.seconds", -1)):
        with pytest.raises(SettingError):
            validate(path, bad)
