import sqlite3
from collections import Counter

import pytest

from cs2grind.casino import Casino, CasinoError, case_price, expected_value, pick, validate_case
from cs2grind.config import Config
from cs2grind.settings import SettingError, validate
from cs2grind.storage import NotEnoughCredits, Store

COIN = [{"name": "A", "value": 150, "chance": 50}, {"name": "B", "value": 50, "chance": 50}]


@pytest.fixture
def casino():
    store = Store(":memory:")
    with store.transaction():
        store.add_credits(1000, "старт")
    return Casino(Config(), store)


def test_price_from_the_users_example():
    assert expected_value(COIN) == 100
    assert case_price(COIN, 0) == 100 and case_price(COIN, 1) == 101
    assert case_price(COIN, 0.1) == 101  # округление не съедает маржу


def test_starter_cases_are_valid_and_never_pay_more_than_they_cost(casino):
    for case in casino.cases():
        validate_case(case)
        assert 90 < case["return"] < 100


def test_draw_matches_the_odds():
    prizes = [{"chance": 70}, {"chance": 29.5}, {"chance": 0.5}]
    seen = Counter(pick(prizes) for _ in range(40000))
    assert abs(seen[0] / 400 - 70) < 1.5 and abs(seen[1] / 400 - 29.5) < 1.5 and 0.2 < seen[2] / 400 < 0.9


@pytest.mark.parametrize("change", [
    {"prizes": [COIN[0], {**COIN[1], "chance": 49}]}, {"prizes": COIN[:1]}, {"margin": 95}, {"name": " "},
    {"prizes": [COIN[0], {**COIN[1], "value": -5}]}, {"prizes": [COIN[0], {**COIN[1], "chance": "50"}]},
    {"prizes": [{**p, "value": 0} for p in COIN]}, {"prizes": "x"},
])
def test_bad_cases_rejected(change):
    with pytest.raises(CasinoError):
        validate_case({"name": "X", "margin": 1, "prizes": COIN, **change})


def test_open_moves_exact_amounts(casino):
    result = casino.open(1, 3)
    won = sum(w["value"] for w in result["wins"])
    assert result["balance"] == 1000 - 303 + won == casino._store.stat("balance")
    totals = casino.view()["totals"]
    assert (totals["count"], totals["spent"], totals["won"]) == (3, 303, won)
    assert casino._store.earned() == 1000  # выигрыш не считается заработком в игре


def test_cannot_go_negative_and_failed_batch_costs_nothing(casino, monkeypatch):
    monkeypatch.setattr("cs2grind.casino.pick", lambda prizes: 0)  # выигрыш 150 окупил бы следующий
    with casino._store.transaction():
        casino._store.set_stat("balance", 150)
    with pytest.raises(NotEnoughCredits):
        casino.open(1, 5)
    assert casino._store.stat("balance") == 150 and casino.view()["totals"]["count"] == 0


def test_upgrade_odds_and_payout(casino, monkeypatch):
    assert casino.upgrade_chance(100, 200) == pytest.approx(0.475)
    monkeypatch.setattr("cs2grind.casino.secrets.randbelow", lambda n: 474_999_999)
    assert casino.upgrade(100, 200)["balance"] == 1100
    monkeypatch.setattr("cs2grind.casino.secrets.randbelow", lambda n: 475_000_000)
    assert casino.upgrade(100, 200)["balance"] == 1000
    for stake, target in ((100, 100), (0, 5), (True, 5), ("1", 5)):
        with pytest.raises(CasinoError):
            casino.upgrade(stake, target)


def test_upgrade_margin_is_hidden(casino, monkeypatch):
    assert "upgrade_margin" not in casino.view()
    for n, won, stop in ((0, True, 0), (474_999_999, True, 0.5), (475_000_000, False, 0.5), (999_999_999, False, 1)):
        monkeypatch.setattr("cs2grind.casino.secrets.randbelow", lambda _, n=n: n)
        result = casino.upgrade(10, 20)
        assert result["won"] is won and result["chance"] == 0.5 and result["roll"] == pytest.approx(stop, abs=1e-6)
        assert (result["roll"] < result["chance"]) is won  # стрелка не спорит с исходом


def test_bonus_once_a_day_and_shop(casino):
    assert casino.claim_bonus() == 100
    with pytest.raises(CasinoError):
        casino.claim_bonus()
    casino.add_item({"name": "Пицца", "price": 600, "icon": "full-pizza"})
    casino.buy(1)
    assert casino._store.stat("balance") == 500
    with pytest.raises(NotEnoughCredits):
        casino.buy(1)
    assert len(casino._store.purchases()) == 1
    casino._store.reset()
    assert casino._store.shop_items() and casino._store.cases() and not casino._store.purchases()


def test_first_version_database_is_upgraded(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE stats (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
        CREATE TABLE history (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, amount INTEGER NOT NULL,
            reason TEXT NOT NULL, balance INTEGER NOT NULL);
        INSERT INTO stats VALUES ('balance', 40), ('kills', 4);
        INSERT INTO history (ts, amount, reason, balance) VALUES (1, 40, 'Убийство', 40);
    """)
    db.commit()
    db.close()
    for _ in range(2):  # повторный запуск не дублирует стартовые кейсы
        store = Store(path)
        assert store.stat("balance") == store.earned() == 40 and len(store.cases()) == 3
        store.close()


def test_old_config_keys_are_migrated():
    config = Config(data={"economy": {"knife": 7, "zeus": 8}, "achievements": {"rarity_rewards": {"mythic": 9}}})
    weapons, rewards = config.section("economy")["weapons"], config.section("achievements")["rewards"]
    assert (weapons["knife"], weapons["taser"], rewards["toasted"], rewards["wallbang"]) == (7, 8, 9, 1000)


def test_settings_validation():
    assert validate("economy.weapons.m249", 5) == (["economy", "weapons", "m249"], 5)
    assert validate("overlay.scale", 1)[1] == 1.0
    for path, value in (
        ("server.host", "0.0.0.0"), ("economy.kill", -1), ("economy.kill", True), ("economy.nope", 1),
        ("economy", {}), ("overlay.accent", "red;"), ("achievements.tiers.kills", [1, 2, 2, 3, 4]),
        ("achievements.disabled", ["zzz"]), ("missions.pool", [{"title": "x"}]), ("overlay.x", "a"),
    ):
        with pytest.raises(SettingError):
            validate(path, value)
