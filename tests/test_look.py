import json

import pytest

from cs2grind.casino import CELLS, Casino, CasinoError
from cs2grind.config import Config
from cs2grind.engine import Engine
from cs2grind.look import DEFAULT_LOOK, FIELDS, PRESETS, LookError, check, full, preset
from cs2grind.server import create_app
from cs2grind.storage import NotEnoughCredits, Store


@pytest.fixture
def store():
    store = Store(":memory:")
    with store.transaction():
        store.add_credits(1000, "старт")
    return store


# ---------- мины ----------
def bombs_of(store):
    return next(v for v in store.game("mines").values() if isinstance(v, list) and v)


def test_mines_hides_bombs_and_pays_the_shown_sum(store):
    casino = Casino(Config(), store)
    started = casino.mines_start(100, 3)
    assert started["balance"] == 900
    bombs = bombs_of(store)
    assert len(set(bombs)) == 3
    assert set(started["game"]) == {"stake", "bombs", "opened", "payout", "ladder"}  # места бомб наружу не уходят
    safe = [c for c in range(CELLS) if c not in bombs]
    assert casino.mines_press(safe[0])["result"] == "safe"
    with pytest.raises(CasinoError):
        casino.mines_press(safe[0])
    with pytest.raises(CasinoError):
        casino.mines_start(100, 3)
    shown = casino.mines_press(safe[1])["game"]["payout"]
    done = Casino(Config(), store).mines_cash()  # партия переживает перезапуск
    assert done["result"] == "won" and done["win"] == shown and done["balance"] == 900 + shown
    assert sorted(done["cells"]) == sorted(bombs)


def test_mines_boom_and_last_key(store):
    casino = Casino(Config(), store)
    casino.mines_start(100, 11)
    bombs = bombs_of(store)
    assert casino.mines_press(bombs[0])["result"] == "boom"
    assert store.stat("balance") == 900 and casino.mines_view()["game"] is None
    casino.mines_start(100, 11)
    last = next(c for c in range(CELLS) if c not in bombs_of(store))
    assert casino.mines_press(last)["win"] == 1140  # 100 * 12 * 0.95


def test_mines_is_never_profitable(store):
    casino = Casino(Config(), store)
    for bombs in range(1, 12):
        alive = 1.0
        for opened in range(1, CELLS - bombs + 1):
            alive *= (CELLS - bombs - opened + 1) / (CELLS - opened + 1)
            assert alive * casino.mines_multiplier(bombs, opened, 5) == pytest.approx(0.95)


def test_mines_rejects_bad_input(store):
    casino = Casino(Config(), store)
    for stake, bombs in ((0, 3), (-5, 3), (True, 3), (100, 0), (100, 12), ("100", 3)):
        with pytest.raises(CasinoError):
            casino.mines_start(stake, bombs)
    with pytest.raises(NotEnoughCredits):
        casino.mines_start(5000, 3)
    with pytest.raises(CasinoError):
        casino.mines_cash()


def test_upgrade_against_a_shop_item(store, monkeypatch):
    casino = Casino(Config(), store)
    casino.add_item({"name": "Мышка", "price": 900, "icon": "gamepad"})
    monkeypatch.setattr("cs2grind.casino.secrets.randbelow", lambda _: 0)
    result = casino.upgrade(100, 1, 1)  # цена берётся из магазина, а не от браузера
    assert result["won"] and result["chance"] == pytest.approx(100 / 900 * 0.95)
    assert store.stat("balance") == 900  # выдан товар, а не кредиты
    with pytest.raises(CasinoError):
        casino.upgrade(100, 900, 999)


# ---------- вид ----------
def test_presets_are_complete_and_different():
    looks = [preset(name) for name in PRESETS]
    assert len(looks) >= 10 and len({json.dumps(x) for x in looks}) == len(looks)
    for name in PRESETS:
        full(PRESETS[name][2], strict=True)
    assert sum(len(fields) for fields in FIELDS.values()) >= 70


def test_look_checks_values():
    for key, value in (("accent", "red"), ("size", 10 ** 6), ("layout", "x"), ("blocks", ["balance", "balance"]), ([], 1)):
        with pytest.raises(LookError):
            check("hud", key, value)
    assert full({"hud": {"accent": "сломано"}}) == DEFAULT_LOOK


def test_old_accent_and_blocks_survive_the_update(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"overlay": {"accent": "ice", "show": {"kd": False}}}), encoding="utf-8")
    look = Config(path).section("look")
    assert look["hud"]["accent"] == look["menu"]["accent"] == "#6fd0ff"
    assert "kd" not in look["hud"]["blocks"] and "balance" in look["hud"]["blocks"]


def test_look_and_art_api(tmp_path):
    config, store = Config(), Store(":memory:")
    engine = Engine(config, store)
    engine.start()
    try:
        client = create_app(engine, store, config, data_dir=tmp_path).test_client()
        post = lambda url, data: client.post(url, json=data)  # noqa: E731
        base = config.section("look")["hud"]
        assert post("/api/look/apply", {"preset": "c4", "parts": ["menu"]}).status_code == 200
        assert config.section("look")["hud"] == base and config.section("look")["menu"] == preset("c4")["menu"]
        assert post("/api/look", {"section": "hud", "key": "accent", "value": "#123456"}).status_code == 200
        assert post("/api/look", {"section": "hud", "key": "accent", "value": "url(x)"}).status_code == 400
        assert post("/api/look/apply", {"look": {"evil": {}}}).status_code == 400
        assert post("/api/look/saved", {"name": "Мой"}).status_code == 200
        assert client.get("/api/look").get_json()["saved"][0]["look"]["hud"]["accent"] == "#123456"
        assert client.delete("/api/look/saved/Мой").get_json()["saved"] == []
        assert post("/api/look/render", {"kind": "hud", "look": {}}).status_code == 503  # без Qt образцов нет

        assert client.get("/api/art/c4").mimetype == "image/svg+xml"
        assert client.put("/api/art/c4", data=b"<html>").status_code == 400
        assert client.put("/api/art/c4", data=b"\x89PNG\r\n\x1a\n123").status_code == 200
        assert client.get("/api/art/c4").mimetype == "image/png"
        client.delete("/api/art/c4")
        assert client.get("/api/art/c4").mimetype == "image/svg+xml"
    finally:
        engine.stop()
