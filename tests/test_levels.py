import pytest

from cs2grind.config import Config
from cs2grind.events import Death, Headshot, Kill, MatchMode, MatchWin, Mvp, RoundEnd, RoundStart
from cs2grind.forge import Forge
from cs2grind.levels import MAX_LEVEL, position
from cs2grind.rules import Rules
from cs2grind.storage import Store


@pytest.fixture
def game():
    out = []
    rules = Rules(Config(), Store(":memory:"), out.append)
    rules.out = out
    return rules


def send(rules, *facts):
    for fact in facts:
        rules.handle(fact)


@pytest.mark.parametrize("kind, kills", [("match", 50), ("deathmatch", 500), ("workshop", 5000)])
def test_second_level_takes(game, kind, kills):
    send(game, MatchMode(kind, kind == "match", 5, "de_mirage", "x"))
    send(game, *[Kill("ak47")] * (kills - 1))
    assert game.levels.view()["level"] == 1
    send(game, Kill("ak47"))
    assert game.levels.view()["level"] == 2 and game.levels.view()["have"] == 0


def test_only_own_play_gives_xp(game):
    send(game, MatchMode("match", True, 5, "de_mirage", "competitive"), RoundStart(fresh=True), RoundEnd(True, 100), MatchWin(13, 1), Death(), Headshot())
    assert game.levels.view()["xp"] == 0
    send(game, Mvp())
    assert game.levels.view()["xp"] == 50
    send(game, MatchMode("farm", map="xp_farm"), Kill("ak47"), MatchMode("other", map="ar_x"), Kill("ak47"))
    assert game.levels.view()["xp"] == 50


def test_level_is_paid_once_and_after_the_round(game):
    send(game, MatchMode("match", True, 5, "de_mirage", "competitive"), RoundStart(fresh=True), *[Kill("ak47")] * 51)
    assert not [e for e in game.out if e["type"] == "level"]
    send(game, RoundEnd(False, 0), RoundEnd(False, 0), Mvp())
    levels = [e for e in game.out if e["type"] == "level"]
    assert [(e["level"], e["reward"], e["card"]) for e in levels] == [(2, 70, None)]
    assert sum(row["amount"] for row in game.store.history(500) if row["reason"] == "Уровень 2") == 70


def test_curve_and_cards(game):
    steps = game.levels.steps()
    assert len(steps) == MAX_LEVEL - 1 and steps[0] == 500 and steps[-1] == 50000 and steps == sorted(steps)
    assert position(sum(steps), steps)[0] == MAX_LEVEL and position(sum(steps) - 1, steps)[0] == MAX_LEVEL - 1
    with game.store.transaction():
        game.levels.gain(sum(steps) + 1000)
        out = game.levels.settle()
        assert len(out) == 99 and not game.levels.settle()
    cards = {card["level"]: card for card in game.store.cards()}
    assert sorted(cards) == list(range(5, 101, 5)) and cards[100]["rarity"] == "gold" and cards[50]["rarity"] in ("red", "gold")
    game.reset()
    assert not game.store.cards() and game.levels.view()["level"] == 1


def test_weapon_levels_by_kills(game):
    forge, store = game.forge, game.store
    needs = forge.needs("nova")
    assert forge.needs("ak47") == [n * 2 for n in needs]
    assert needs[0] == 100 and needs[-1] == 1500 and needs == sorted(needs) and len(needs) == 10
    levels = lambda: {w["id"]: w["level"] for g in forge.view()["groups"] for w in g["weapons"]}  # noqa: E731
    send(game, MatchMode("match", True, 5, "de_mirage", "competitive"), RoundStart(fresh=True), *[Kill("ak47")] * 199)
    assert levels()["ak47"] == 0
    send(game, Kill("ak47"))
    assert levels()["ak47"] == 1 and levels()["m4a1"] == 0
    assert len([e for e in game.out if e["type"] == "notice" and "AK-47" in e["title"]]) == 1
    send(game, MatchMode("deathmatch", map="de_mirage", name="deathmatch"), *[Kill("ssg08")] * 999)
    assert levels()["ssg08"] == 0
    send(game, Kill("ssg08"))
    assert levels()["ssg08"] == 1
    send(game, Kill("banana"), MatchMode("workshop", map="aim_botz"), *[Kill("p90")] * 7)
    assert store.game("guns")["p90"] == 0.07 and "banana" not in store.game("guns")
    with store.transaction():
        store.save_game("guns", {"ak47": sum(needs) * 2})
        store.set_stat("level", 1)

    def pay(*facts):
        before = store.stat("balance")
        send(game, *facts)
        return round(store.stat("balance") - before, 1)

    send(game, MatchMode("match", True, 5, "de_mirage", "competitive"), RoundStart(fresh=True))
    game._config.update("achievements", disabled=["kills", "headshots"])
    assert pay(Kill("ak47", headshot=True)) == 30  # (10 + 5) × 2
    send(game, RoundStart())
    assert pay(Kill("ak47"), Headshot()) == 30  # хедшот пришёл отдельно
    send(game, RoundStart())
    assert pay(Kill("m4a1")) == 10
    send(game, MatchMode("deathmatch", map="de_mirage", name="deathmatch"))
    assert pay(Kill("ak47")) == 2 and pay(Kill("ak47", headshot=True)) == 3
    send(game, MatchMode("workshop", map="aim_botz"))
    assert pay(Kill("ak47")) == 0.1


def test_every_tenth_level_adds_ten_percent(game):
    store = game.store
    game._config.update("achievements", disabled=["kills", "headshots", "round_wins", "rounds"])
    with store.transaction():
        store.set_stat("xp", sum(game.levels.steps()[:39]))
        store.set_stat("level", 40)
    assert game.levels.view()["boost"] == 40

    def pay(*facts):
        before = store.stat("balance")
        send(game, *facts)
        return round(store.stat("balance") - before, 1)

    send(game, MatchMode("match", True, 5, "de_mirage", "competitive"), RoundStart(fresh=True))
    assert pay(Kill("ak47")) == 14 and pay(RoundEnd(True, 100)) == 56
    send(game, MatchMode("workshop", map="aim_botz"))
    assert pay(*[Kill("ak47")] * 100) == 14  # 0,1 + 40% без потерь на округлении


def test_paid_upgrades_are_refunded_once():
    store = Store(":memory:")
    with store.transaction():
        store.add_credits(5000, "старт")
        store.spend(1000, "Прокачка", "forge")
        store.spend(1350, "Прокачка", "forge")
        store.save_game("forge", {"ak47": 2})
    Forge(Config(), store)
    Forge(Config(), store)
    assert store.stat("balance") == 5000 and store.game("forge") is None
