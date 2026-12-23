import json
import time

import pytest

from cs2grind.config import Config, ConfigError
from cs2grind.engine import Engine
from cs2grind.server import create_app
from cs2grind.storage import Store


@pytest.fixture
def ctx():
    config, store = Config(), Store(":memory:")
    engine = Engine(config, store)
    engine.start()
    yield engine, store, config
    engine.stop()


def settle(engine):
    while not engine._queue.empty():
        time.sleep(0.01)
    time.sleep(0.1)


def test_debug_flow_and_reset(ctx):
    engine, store, config = ctx
    client = create_app(engine, store, config, debug=True).test_client()
    assert client.post("/api/debug/ace").status_code == 200
    settle(engine)
    state = client.get("/api/state").get_json()
    assert state["stats"]["aces"] == 1 and state["session"]["streak"] == 5
    assert client.get("/api/history").get_json()[0]["amount"] > 0
    assert client.post("/api/reset", json={}).status_code == 400
    client.post("/api/reset", json={"confirm": "RESET"})
    settle(engine)
    assert client.get("/api/state").get_json()["balance"] == 0


def test_every_scenario_runs(ctx):
    engine, store, config = ctx
    client = create_app(engine, store, config, debug=True).test_client()
    for item in client.get("/api/debug").get_json()["scenarios"]:
        assert client.post(f"/api/debug/{item['id']}").status_code == 200
    settle(engine)
    state = client.get("/api/state").get_json()
    assert all(r["unlocked_at"] for r in state["rare"])


def test_debug_is_closed_by_default(ctx):
    client = create_app(*ctx[:2], ctx[2]).test_client()
    assert client.post("/api/debug/ace").status_code == 404


def test_foreign_sites_are_rejected(ctx):
    client = create_app(*ctx[:2], ctx[2], debug=True).test_client()
    evil = {"Origin": "https://evil.example"}
    assert client.post("/api/reset", json={"confirm": "RESET"}, headers=evil).status_code == 403
    assert client.post("/", json={}, headers=evil).status_code == 403
    assert client.get("/api/state", headers={"Host": "evil.example"}).status_code == 403


def test_gsi_tolerates_garbage_and_checks_token(ctx):
    engine, store, config = ctx
    client = create_app(engine, store, config).test_client()
    assert client.post("/", data="nope").status_code == 400
    assert client.post("/", json={"map": True, "player": False, "round": []}).status_code == 200
    assert client.post("/", json={"map": {"name": "x", "phase": "live"}, "round": 1, "player": {"state": 3}}).status_code == 200
    config.update("gsi", auth_token="secret")
    assert client.post("/", json={}).status_code == 401
    assert client.post("/", json={"auth": {"token": "secret"}}).status_code == 200


def test_config_defaults_and_broken_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"economy": {"kill": 99}}')
    config = Config(path)
    assert config.section("economy")["kill"] == 99 and config.section("economy")["plant"] == 20
    config.update("overlay", scale=1.5)
    assert json.loads(path.read_text())["overlay"]["scale"] == 1.5
    path.write_text("{oops")
    with pytest.raises(ConfigError):
        Config(path)
    assert path.read_text() == "{oops"


def test_shipped_config_matches_defaults():
    from pathlib import Path

    from cs2grind.config import DEFAULTS
    shipped = json.loads((Path(__file__).parents[1] / "config.json").read_text(encoding="utf-8"))
    assert {k: set(v) for k, v in shipped.items()} == {k: set(v) for k, v in DEFAULTS.items()}


def test_settings_shop_and_cases_over_http(ctx):
    engine, store, config = ctx
    client = create_app(engine, store, config, debug=True).test_client()
    assert client.post("/api/settings", json={"path": "economy.kill", "value": 42}).status_code == 200
    assert config.section("economy")["kill"] == 42
    assert client.post("/api/settings", json={"path": "server.port", "value": 1}).status_code == 400
    client.post("/api/debug/credits")
    assert client.post("/api/shop", json={"name": "Кофе", "price": 10}).status_code == 200
    assert len(client.post("/api/shop/1/buy").get_json()["purchases"]) == 1
    assert client.post("/api/casino/open", json={"id": 1, "count": 2}).status_code == 200
    assert client.post("/api/casino/open", json={"id": 99}).status_code == 400
    assert client.post("/api/casino/upgrade", json={"stake": 10**8, "target": 10**9}).status_code == 402
    assert client.delete("/api/cases/1").status_code == 200
    client.post("/api/debug/mission")
    settle(engine)
    assert client.get("/api/state").get_json()["mission"]
