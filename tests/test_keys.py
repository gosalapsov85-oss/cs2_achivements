import pytest

from cs2grind.config import Config
from cs2grind.keys import KeyWatch, parse


def test_keys_are_noticed_once():
    keys = {}
    watch = KeyWatch({"menu": "F8", "panel": "F9", "other": "Ctrl+F9", "off": ""}, lambda code: keys.get(code, 0))
    assert watch.poll() == []
    keys[0x77] = 0x8001
    assert watch.poll() == ["menu"]
    keys[0x77] = 0x8000
    assert watch.poll() == [] and watch.poll() == []  # держат
    keys[0x77] = 0
    assert watch.poll() == []
    keys[0x77] = 1  # нажали и отпустили между опросами
    assert watch.poll() == ["menu"]
    keys.update({0x77: 0, 0x78: -0x8000, 0x11: -0x8000})  # c_short приходит отрицательным
    assert watch.poll() == ["other"]
    keys[0x78] = 0
    watch.poll()
    keys.update({0x78: -0x8000, 0x11: 0, 0x10: -0x8000})  # Shift в игре зажат, F9 всё равно работает
    assert watch.poll() == ["panel"]


def test_key_held_while_binding_does_not_fire():
    assert KeyWatch({"menu": "F8"}, lambda _code: 0x8000).poll() == []


def test_every_default_key_is_known():
    for key in Config().section("hotkeys").values():
        assert not key or parse(key)
    with pytest.raises(KeyError):
        parse("Ctrl+Nope")
