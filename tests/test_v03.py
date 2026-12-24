"""Версия 0.3: профиль по режимам, оружие в DM, звуки, интерфейсы."""
import io
import json
import sqlite3
import wave

import pytest

from cs2grind.config import Config
from cs2grind.engine import Engine
from cs2grind.events import Death, Headshot, Kill, MatchMode, MatchWin
from cs2grind.look import PRESETS, full, preset
from cs2grind.profile import ProfileError
from cs2grind.rules import Rules
from cs2grind.server import SOUNDS, create_app
from cs2grind.settings import SettingError, validate
from cs2grind.sounds import SETS, Library, SoundError, collection
from cs2grind.storage import Store


@pytest.fixture
def rules():
    return Rules(Config(), Store(":memory:"), lambda _event: None)


def send(rules, *facts):
    for fact in facts:
        rules.handle(fact)
    rules.flush()


def play(rules, mode, kind="match", name="competitive", kills=2, deaths=1, map_name="de_mirage"):
    send(rules, MatchMode(kind, kind == "match", 5, map_name, name), *[Kill("ak47")] * kills, *[Death()] * deaths)
    return {m["id"]: m for m in rules.profile.view()["modes"]}.get(mode)


def test_deagle_and_headshot_in_dm(rules):
    send(rules, MatchMode("deathmatch", False, 0, "de_mirage", "deathmatch"))
    seen = 0
    for facts, pay in (([Kill("ak47")], 1), ([Kill("deagle")], 1.5), ([Kill("deagle", headshot=True)], 2.3), ([Kill("ak47", headshot=True)], 1.5),
                       ([Kill("deagle"), Headshot()], 2.3)):
        send(rules, *facts)
        balance = rules.store.stat("balance")
        assert round(balance - seen, 1) == pay, facts
        seen = balance
    assert validate("economy.dm_weapons.awp", 0.5)[1] == 0.5
    with pytest.raises(SettingError):
        validate("economy.dm_weapons.awp", 0.25)


def test_profile_splits_modes_and_skips_workshop(rules):
    assert play(rules, "competitive")["kills"] == 2
    send(rules, MatchWin(13, 8))
    rules.profile.set_ranked("premier")
    assert play(rules, "premier", kills=3)["kills"] == 3
    assert play(rules, "deathmatch", "deathmatch", "deathmatch", kills=5)["deaths"] == 1
    before = rules.profile.view()["modes"]
    play(rules, "other", "workshop", "custom", map_name="workshop/1/aim_botz")
    view = rules.profile.view()
    assert view["modes"] == before
    first = view["matches"][-1]
    assert (first["us"], first["them"], first["wins"], first["finished"]) == (13, 8, 1, 1)
    rules.profile.move(first["id"], "premier")
    assert {m["id"] for m in rules.profile.view()["modes"]} == {"premier", "deathmatch"}
    rules.profile.remove(first["id"])
    assert len(rules.profile.view()["matches"]) == 2
    for wrong in ("old", "faceit"):
        with pytest.raises(ProfileError):
            rules.profile.move(view["matches"][0]["id"], wrong)


def test_removing_the_running_match_starts_a_new_one(rules):
    play(rules, "competitive")
    rules.profile.remove(rules.profile.view()["live"])
    send(rules, Kill("ak47"))
    assert rules.profile.view()["modes"][0]["kills"] == 1


def test_old_base_keeps_total_kd(tmp_path):
    path = tmp_path / "profile.db"
    store = Store(path)
    with store.transaction():
        store._db.execute("INSERT INTO stats VALUES ('kills', 40)")
    store.close()
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE matches")
        db.execute("PRAGMA user_version = 2")
    for _ in range(2):  # второй запуск не должен прибавить ещё раз
        store = Store(path)
        assert [(m["mode"], m["kills"]) for m in store.match_totals()] == [("old", 40)]
        store.close()


def wav(seconds=0.1):
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(44100)
        f.writeframes(b"\0\0" * int(44100 * seconds))
    return out.getvalue()


def test_every_chosen_sound_exists():
    library = Library(SOUNDS, Store(":memory:"))
    for name in SETS:
        for action, item in collection(name).items():
            assert not item["file"] or library.paths(item["file"]), (name, action)
    for group in library.groups:
        for item in group["items"]:
            assert all((SOUNDS / f"{file}.wav").exists() for file in item["files"])


def test_sound_api(tmp_path):
    config, store = Config(), Store(":memory:")
    engine = Engine(config, store)
    engine.start()
    try:
        client = create_app(engine, store, config, data_dir=tmp_path).test_client()
        assert client.get("/sounds/fanfare.wav").data[:4] == b"RIFF"
        assert client.get("/sounds/..%2Fmain.wav").status_code == 404
        post = lambda path, value: client.post("/api/settings", json={"path": path, "value": value}).status_code
        assert post("sounds.win.file", "steel2") == 200 and post("sounds.win.file", "nope") == 400
        assert post("sounds.win.volume", 150) == 200 and post("sounds.win.volume", 300) == 400
        added = client.post("/api/sounds/own?name=Мой", data=wav()).get_json()["added"]
        assert client.get(f"/sounds/{added}.wav").data == wav() and post("sounds.win.file", added) == 200
        assert client.post("/api/sounds/own", data=b"mp3").status_code == 400
        assert client.delete(f"/api/sounds/own/{added}").status_code == 200 and client.get(f"/sounds/{added}.wav").status_code == 404
        assert client.post("/api/sounds/set", json={"id": "band"}).status_code == 200 and config.section("sounds")["win"]["file"] == "steel2"
        assert client.get("/api/profile").get_json()["ranked"] == "competitive"
        assert client.post("/api/profile/ranked", json={"mode": "premier"}).get_json()["ranked"] == "premier"
        with pytest.raises(SoundError):
            collection("nope")
    finally:
        engine.stop()


def _light(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_menus_are_readable():
    assert len(PRESETS) >= 35
    for name in PRESETS:
        menu = preset(name)["menu"]
        for front, back, need in (("text", "panel", 6), ("text", "raised", 4.5), ("muted", "panel", 4), ("muted", "bg", 4), ("muted", "bg2", 4)):
            a, b = sorted((_light(menu[front]), _light(menu[back])))
            assert (b + 0.05) / (a + 0.05) >= need, (name, front, back)


def test_old_look_keeps_its_background(tmp_path):
    assert full({"menu": {"bg": "#112233"}})["menu"]["bg2"] == "#112233"
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"version": 5, "look": {"menu": {"nav": "top", "bg": "#112233"}}}), encoding="utf-8")
    menu = Config(path).section("look")["menu"]
    assert menu["nav"] == "side" and menu["bg2"] == "#112233"
