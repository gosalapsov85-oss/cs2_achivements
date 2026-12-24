import pytest

from cs2grind import servers
from cs2grind.server import create_app
from cs2grind.servers import ServerError, Servers, parse
from cs2grind.storage import Store
from test_server import ctx  # noqa: F401


@pytest.mark.parametrize("text, expected", [
    ("1.2.3.4:27020", ("1.2.3.4", 27020, "")),
    (" connect 1.2.3.4:27020 ", ("1.2.3.4", 27020, "")),
    ("connect 1.2.3.4", ("1.2.3.4", 27015, "")),
    ("connect 1.2.3.4:27020; password abc", ("1.2.3.4", 27020, "abc")),
    ("password abc; connect dm.site.ru:27020", ("dm.site.ru", 27020, "abc")),
    ("steam://connect/1.2.3.4:27020", ("1.2.3.4", 27020, "")),
    ("steam://connect/1.2.3.4:27020/p%40ss", ("1.2.3.4", 27020, "p@ss")),
    ("steam://run/730//+connect%201.2.3.4:27020", ("1.2.3.4", 27020, "")),
    ("steam://rungameid/730//+password abc +connect 1.2.3.4:27020", ("1.2.3.4", 27020, "abc")),
])
def test_addresses(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize("text", ["", "привет", "https://site.ru", "steam://run/440//+connect 1.2.3.4:1", "steam://uninstall/730", "1.2.3.4:99999", "connect localhost:80"])
def test_bad_addresses(text):
    with pytest.raises(ServerError):
        parse(text)


def test_connect_builds_its_own_link(monkeypatch):
    out = []
    service = Servers(Store(":memory:"), out.append)
    monkeypatch.setattr(servers.socket, "gethostbyname", lambda host: "9.9.9.9")
    service.connect("steam://run/730//+connect dm.site.ru:27020 +quit")
    assert out == [{"type": "connect", "address": "dm.site.ru:27020", "url": "steam://connect/9.9.9.9:27020"}]
    assert service.connect("connect 1.1.1.1:1; password a/b", launch=False)["url"] == "steam://connect/1.1.1.1:1/a%2Fb" and len(out) == 1
    for port in range(2, 12):
        service.connect(f"1.1.1.1:{port}")
    recent = [r["address"] for r in service.view()["recent"]]
    assert len(recent) == 6 and recent[0] == "1.1.1.1:11"


def test_own_sites(ctx):  # noqa: F811
    web = create_app(*ctx).test_client()
    assert [s["id"] for s in web.get("/api/servers").json["sites"]][:3] == ["cybershoke", "xplay", "yooma"]
    own = web.post("/api/servers/sites", json={"url": "site.ru/cs2"}).json["own"]
    assert own == [{"id": 1, "name": "site.ru", "url": "https://site.ru/cs2"}]
    for bad in ("javascript://a.b", "file:///c:/x", "", "https://a b.ru"):
        assert web.post("/api/servers/sites", json={"url": bad}).status_code == 400
    assert web.delete("/api/servers/sites/1").json["own"] == []


def test_crystals(ctx):  # noqa: F811
    engine, store, config = ctx
    web = create_app(engine, store, config).test_client()
    with store.transaction():
        store.add_credits(2500.5, "старт")
    assert web.post("/api/crystals", json={"count": 3}).status_code == 402
    for bad in (0, -1, 1.5, True, "1", None):
        assert web.post("/api/crystals", json={"count": bad}).status_code == 400
    assert web.post("/api/crystals", json={"count": 2}).json == {"crystals": 2, "balance": 500.5}
