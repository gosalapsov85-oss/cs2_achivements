import io
import json

import pytest
from test_game import Game
from test_server import ctx, settle  # noqa: F401

from cs2grind.config import DEFAULTS, _migrate
from cs2grind.events import Death, Kill, MatchLoss, MatchMode, MatchWin, RoundEnd, RoundStart
from cs2grind.scene import LOST, PRESETS, TYPES, Scene, SceneError
from cs2grind.server import create_app
from cs2grind.storage import Store

GIF = b"GIF89a" + b"\0" * 20


def make(tmp_path=None, bet=None):
    store, sent = Store(":memory:"), []
    return Scene(store, sent.append, lambda: bet, tmp_path), store, sent


def data(scene, kind):
    return next(b for b in scene.view()["blocks"] if b["type"] == kind)


def test_series_counts_matches_until_decided():
    scene, store, _ = make()
    block = scene.add("series")
    scene.on_fact(MatchMode("match", True, 5, "de_dust2"))
    for fact in (MatchWin(), MatchLoss(), MatchWin(), MatchWin()):  # четвёртый матч уже не этой серии
        scene.on_fact(fact)
    assert data(scene, "series")["data"] == {"us": 2, "them": 1}
    scene.act(block, "them", 1)
    scene.act(block, "us", 1)
    assert data(scene, "series")["data"] == {"us": 2, "them": 2}
    assert Scene(store, print, lambda: None).view()["blocks"][0]["data"]["us"] == 2  # пережило перезапуск
    scene.act(block, "reset")
    scene.on_fact(MatchMode("deathmatch"))
    scene.on_fact(MatchWin())
    assert data(scene, "series")["data"] == {"us": 0, "them": 0}


def test_alive_counts_own_kills_and_keys():
    scene, _, _ = make()
    block = scene.add("alive")
    scene.edit(block, {"when": "last"})
    assert data(scene, "alive")["show"] is False
    scene.on_fact(MatchMode("match", True, 5, "de_dust2"))
    scene.on_fact(Kill())
    for _ in range(4):
        scene.alive("us", -1)
    now = data(scene, "alive")
    assert (now["data"]["us"], now["data"]["them"], now["show"]) == (1, 4, True)
    scene.on_fact(Death())
    assert data(scene, "alive")["data"]["us"] == 0 and data(scene, "alive")["show"] is False
    scene.on_fact(RoundStart(fresh=True))
    assert data(scene, "alive")["data"]["us"] == 5
    scene.look(None, (3, 2))  # наблюдатель: верим игре, свои догадки выключены
    scene.on_fact(Kill())
    assert data(scene, "alive")["data"]["them"] == 2


def test_alive_is_known_only_to_observers():
    g = Game()
    assert g.tracker.alive() is None
    g.p["allplayers"] = {"7": {"team": "CT", "state": {"health": 100}}}  # только сам игрок
    g.send()
    assert g.tracker.alive() is None
    g.p["allplayers"] = {str(i): {"team": "CT" if i < 5 else "T", "state": {"health": 100 if i % 2 else 0}} for i in range(10)}
    g.send()
    assert g.tracker.alive() == (2, 3)


def test_challenge_streak_counter_and_round_blocks():
    scene, _, _ = make()
    for kind in ("challenge", "streak", "counter", "score"):
        block = scene.add(kind)
    scene.edit(block, {"when": "round"})
    for weapon in ("deagle", "ak47", "deagle"):
        scene.on_fact(Kill(weapon))
    scene.count_key()
    assert [data(scene, k)["data"]["count"] for k in ("challenge", "streak", "counter")] == [2, 3, 1]
    scene.on_fact(Death())
    assert data(scene, "streak")["data"]["count"] == 0
    assert data(scene, "score")["show"] is False  # нет матча
    scene.look({"us": 1, "them": 0, "recent": [True]})
    scene.on_fact(RoundEnd(True, 100))
    assert data(scene, "score")["show"] > 0


def test_scenes_keep_work_and_counters():
    scene, _, _ = make()
    scene.act(scene.add("counter"), "add")
    scene.preset("Стример")
    assert scene.schema()["saved"] == [LOST]  # несохранённое не пропало
    assert data(scene, "counter")["data"]["count"] == 1
    scene.save_as("Моя")
    scene.add("text")
    scene.load(LOST)
    assert [b["type"] for b in scene.view()["blocks"]] == ["counter"]
    scene.next_scene()
    assert scene.view()["current"] == "Моя" and scene.view()["blocks"][-1]["type"] == "text"  # правки сохранились сами
    assert all(b["type"] in TYPES for blocks in PRESETS.values() for b in blocks)


def test_share_file_with_pictures(tmp_path):
    scene, _, _ = make(tmp_path / "a")
    name = scene.save_image(GIF)
    scene.edit(scene.add("image"), {"file": name})
    shared = json.loads(json.dumps(scene.export()))
    other, _, _ = make(tmp_path / "b")
    other.import_file(shared)
    assert data(other, "image")["show"] is True and (tmp_path / "b" / name).read_bytes() == GIF
    assert other.view()["current"] == "Сцена"
    for bad in ({}, {**shared, "blocks": [{"type": "nope"}]}, {**shared, "images": {name: "PHN2Zz4="}},
                {**shared, "blocks": [{"type": "image", "file": "../../profile.db"}]}, {**shared, "blocks": [{"type": "text"}] * 41},
                {**shared, "blocks": [{"type": "text", "x": float("nan")}]}):
        with pytest.raises(SceneError):
            other.import_file(bad)
    assert len(other.view()["blocks"]) == 1


def test_edit_rejects_garbage():
    scene, _, _ = make()
    block = scene.add("text")
    for bad in ({"size": 5}, {"size": True}, {"color": "red"}, {"shape": "blob"}, {"text": "х" * 121}, {"x": "a"}):
        with pytest.raises(SceneError):
            scene.edit(block, bad)
    scene.edit(block, {"x": 3, "type": "image", "text": "привет"})
    assert scene.view()["blocks"][0]["x"] == 1 and scene.view()["blocks"][0]["type"] == "text"


def test_api(ctx, tmp_path):  # noqa: F811
    engine, store, config = ctx
    app = create_app(engine, store, config, data_dir=tmp_path)
    web = app.test_client()
    added = web.post("/api/scene/blocks", json={"type": "series"}).get_json()["added"]
    assert web.post(f"/api/scene/blocks/{added}/act", json={"action": "us"}).get_json()["blocks"][0]["data"]["us"] == 1
    assert web.patch(f"/api/scene/blocks/{added}", json={"best": 5}).get_json()["blocks"][0]["best"] == 5
    assert web.post("/api/scene/blocks", json={"type": ["x"]}).status_code == 400
    name = web.put("/api/scene/image", data=io.BytesIO(GIF)).get_json()["file"]
    assert web.get(f"/api/scene/image/{name}").data == GIF and web.get("/api/scene/image/..%2Fprofile.db").status_code == 404
    assert web.put("/api/scene/image", data=b"<svg/>").status_code == 400
    assert web.post("/api/scene/import", data=web.get("/api/scene/export").data, content_type="application/json").status_code == 200
    app.config["ACTIONS"]["ally_down"]()
    assert web.get("/api/scene").get_json()["alive"][0] == 4
    web.post("/api/reset", json={"confirm": "RESET"})
    settle(engine)
    assert web.get("/api/scene").get_json()["blocks"]  # сброс прогресса раскладку не трогает


def test_new_defaults_reach_old_config():
    old = {"version": 4, "fun": {"place": "center", "size": 70}, "stage": {"finish": "kick"}, "hotkeys": {"bet": "Home"}}
    new = _migrate(old)
    assert "place" not in new["fun"] and new["stage"]["finish"] == "smooth" and new["hotkeys"]["ally_down"] == ""
    assert DEFAULTS["fun"]["place"] == "top-right"
