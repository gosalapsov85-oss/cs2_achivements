"""Дробные кредиты, минимальная ставка, накрутка, перенос прогресса."""
import json
import os
import time

import pytest

from cs2grind.antifarm import KillWatch, is_farm_map
from cs2grind.casino import Casino, CasinoError, case_price
from cs2grind.config import DEFAULTS, FARM_MAPS, Config
from cs2grind.events import Death, Kill, MatchMode, RoundStart
from cs2grind.home import KEEP_BACKUPS, backup, prepare
from cs2grind.money import money, parse
from cs2grind.rules import Rules
from cs2grind.settings import SettingError, validate
from cs2grind.storage import Store

CFG = DEFAULTS["antifarm"]


@pytest.fixture
def rules():
    out = []
    rules = Rules(Config(), Store(":memory:"), out.append)
    rules.out = out
    return rules


def test_tenths_add_up_exactly():
    store = Store(":memory:")
    with store.transaction():
        for _ in range(1000):
            store.add_credits(0.1, "мастерская")
    assert store.stat("balance") == 100 and isinstance(store.stat("balance"), int)
    assert store.earned() == 100
    assert money(0.1 + 0.2) == 0.3
    assert parse(0.15, 0, 1) is None and parse(True, 0, 1) is None and parse(float("nan"), 0, 1) is None


def test_settings_accept_tenths_only_for_credits():
    assert validate("economy.side_modes.workshop", 0.5)[1] == 0.5
    assert validate("achievements.tier_rewards", [0.5, 1, 2, 3, 4])[1][0] == 0.5
    for path, value in (("economy.kill", 0.25), ("achievements.brink_hp", 1.5), ("casino.min_stake", 0.5), ("antifarm.maps", ["de"])):
        with pytest.raises(SettingError):
            validate(path, value)


def test_minimum_stake_everywhere():
    store = Store(":memory:")
    with store.transaction():
        store.add_credits(100, "старт")
    casino = Casino(Config(), store)
    for play in (lambda: casino.mines_start(9.9, 3), lambda: casino.upgrade(9.9, 50)):
        with pytest.raises(CasinoError):
            play()
    cheap = {"name": "Мелочь", "margin": 1, "prizes": [{"name": "а", "value": 5, "chance": 50}, {"name": "б", "value": 1, "chance": 50}]}
    with pytest.raises(CasinoError):
        casino.save_case(None, cheap)
    assert store.stat("balance") == 100
    casino.mines_start(10.5, 3)
    assert store.stat("balance") == 89.5


def test_fractional_prizes_keep_the_margin():
    prizes = [{"value": 20.5, "chance": 50}, {"value": 10.2, "chance": 50}]
    assert case_price(prizes, 1) == 15.5
    assert case_price(prizes, 0.001) > 15.35


def test_deathmatch_kd_is_separate(rules):
    rules.handle(MatchMode("match", True, 5))
    rules.handle(Kill("ak47"))
    rules.handle(MatchMode("deathmatch"))
    for _ in range(4):
        rules.handle(Kill("ak47"))
    rules.handle(Death())
    snap = rules.snapshot()
    assert snap["session"]["kills"] == 1 and not snap["session"].get("deaths")
    assert snap["sides"]["deathmatch"] == {"kills": 4, "streak": 0, "headshots": 0, "deaths": 1}
    rules.new_session()
    assert rules.snapshot()["session"] == {} and rules.snapshot()["sides"] == {}
    assert rules.snapshot()["balance"] == 14


# ---------- накрутка ----------
def test_training_with_bots_is_fine():
    watch = KillWatch()
    for i in range(3999):  # 6 убийств в секунду, больше десяти минут
        assert not watch.too_fast(i / 6, CFG) and not watch.wear(i / 6, CFG)


def test_eight_kills_a_second_are_too_many():
    seven, eight = KillWatch(), KillWatch()
    assert not any(seven.too_fast(i * 0.1, CFG) for i in range(7))
    assert [eight.too_fast(i * 0.1, CFG) for i in range(8)][-1]


def test_long_farming_needs_a_new_visit(rules):
    rules._config.set(["antifarm", "map_kills"], 20)
    rules.handle(MatchMode("workshop"))
    for i in range(25):  # убийств уже хватает, времени ещё нет
        rules.handle(Kill("ak47"), now=i)
    assert rules.snapshot()["sides"]["workshop"]["kills"] == 25 and not rules.snapshot()["worn"]
    for i in range(5):
        rules.handle(Kill("ak47"), now=601 + i)
    snap = rules.snapshot()
    assert snap["sides"]["workshop"]["kills"] == 26 and snap["worn"] and not snap["ban"]
    assert [e["type"] for e in rules.out].count("ban") == 1
    rules.handle(MatchMode()), rules.handle(MatchMode("workshop"))  # вышли и зашли
    rules.handle(Kill("ak47"), now=700)
    assert rules.snapshot()["sides"]["workshop"]["kills"] == 27 and not rules.snapshot()["worn"]


def test_ban_stops_everything_and_can_be_lifted(rules):
    rules.handle(MatchMode("deathmatch"))
    for i in range(12):
        rules.handle(Kill("ak47"), now=100 + i * 0.05)
    snap = rules.snapshot()
    assert snap["balance"] == 7 and snap["sides"]["deathmatch"]["kills"] == 7
    assert 295 < snap["ban"]["until"] - time.time() <= 300
    assert [e["type"] for e in rules.out].count("ban") == 1
    again = Rules(Config(), rules.store, lambda e: None)  # перезапуск паузу не снимает
    assert again.ban()
    rules.lift_ban()
    rules.handle(Kill("ak47"), now=200)
    assert rules.snapshot()["balance"] == 8 and rules.snapshot()["ban"] is None


def test_old_threshold_is_raised_but_own_choice_stays():
    old = Config(data={"version": 2, "antifarm": {"kills_per_second": 6, "kills_per_half_minute": 20}}).section("antifarm")
    assert old["kills_per_second"] == 8 and "kills_per_half_minute" not in old
    assert Config(data={"version": 2, "antifarm": {"kills_per_second": 12}}).section("antifarm")["kills_per_second"] == 12
    assert Config(data={"version": 3, "antifarm": {"kills_per_second": 6}}).section("antifarm")["kills_per_second"] == 6


def test_round_after_ban_is_counted_right(rules):
    rules.handle(MatchMode("match", True, 5))
    rules.handle(RoundStart())
    with rules.store.transaction():
        rules.start_ban("проверка")
    rules.handle(Kill("ak47"), now=1)
    rules.lift_ban()
    rules.handle(RoundStart(fresh=True))
    rules.handle(Kill("ak47"), now=9)
    assert rules.store.stat("balance") == 10


def test_farm_maps():
    for name in ("workshop/1/stattrak_farm", "AFK_XP"):
        assert is_farm_map(name, FARM_MAPS)
    for name in ("de_dust2", "de_mirage", "cs_office", "de_ancient", "de_overpass", "ar_baggage", "de_vertigo", "workshop/1/aim_botz"):
        assert not is_farm_map(name, FARM_MAPS)


def test_farm_map_counts_nothing(rules):
    rules.handle(MatchMode("farm"))
    rules.handle(Kill("ak47"), now=1)
    snap = rules.snapshot()
    assert not snap["balance"] and not snap["session"] and not snap["sides"]


# ---------- сохранения ----------
def old_version(folder, credits, when):
    store = Store(folder / "data" / "profile.db")
    with store.transaction():
        store.add_credits(credits, "старое")
    (folder / "config.json").write_text(json.dumps({"economy": {"kill": 77, "side_modes": {"workshop": 0}}}), encoding="utf-8")
    (folder / "data" / "c4.png").write_bytes(b"png")
    for file in (folder / "data").iterdir():
        os.utime(file, (when, when))
    return store


def test_progress_moves_from_the_last_used_version(tmp_path):
    root, home = tmp_path / "new" / "app", tmp_path / "appdata"
    root.mkdir(parents=True)
    a = old_version(tmp_path / "v1", 50, 1000)
    b = old_version(tmp_path / "v3" / "cs2-main", 900, 2000)  # база открыта: последние записи ещё в WAL
    assert prepare(root, home) == tmp_path / "v3" / "cs2-main"
    config, store = Config(home / "config.json"), Store(home / "profile.db")
    assert store.stat("balance") == 900 and (home / "c4.png").read_bytes() == b"png"
    assert config.section("economy")["kill"] == 77
    assert config.section("economy")["side_modes"]["workshop"] == 0.1
    with store.transaction():
        store.add_credits(1, "новое")
    assert prepare(root, home) is None and store.stat("balance") == 901  # второй раз не перезаписывает
    config.set(["economy", "side_modes", "workshop"], 0)
    assert Config(home / "config.json").section("economy")["side_modes"]["workshop"] == 0  # свой выбор остаётся
    assert b.stat("balance") == 900
    a.close(), b.close(), store.close()


def test_fresh_install_and_backups(tmp_path):
    root, home = tmp_path / "x" / "app", tmp_path / "home"
    root.mkdir(parents=True)
    assert prepare(root, home) is None
    backup(home)
    Store(home / "profile.db").close()
    (home / "backups").mkdir(exist_ok=True)
    for day in range(1, 10):
        (home / "backups" / f"profile-2020-01-0{day}.db").write_bytes(b"")
    backup(home)
    names = sorted(p.name for p in (home / "backups").iterdir())
    assert len(names) == KEEP_BACKUPS and names[-1] == f"profile-{time.strftime('%Y-%m-%d')}.db"
