"""Серверы сообщества: сайты, где их выбирают, и вход по адресу или ссылке.

Вход идёт штатной ссылкой Steam steam://connect/IP:порт. Адрес всегда собираем заново из разобранных частей,
поэтому сайт не может передать через нас другую команду Steam.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import time
from typing import Callable
from urllib.parse import quote, unquote, urlsplit

from .storage import Store

BOARD, RECENT, OWN = "servers", 6, 20
SITES = (
    {"id": "cybershoke", "name": "CYBERSHOKE", "url": "https://cybershoke.net/cs2", "note": "Больше всего режимов", "pages": [
        (name, f"https://cybershoke.net/cs2/servers/{page}") for name, page in
        (("DM", "dm"), ("Ретейки", "retake"), ("Дуэли", "duels"), ("AWP", "awp"), ("Сёрф", "surf"), ("Бхоп", "bhop"), ("KZ", "kz"))]},
    {"id": "xplay", "name": "XPLAY.GG", "url": "https://xplay.gg", "note": "Тренировка, за задания дают их монеты", "pages": []},
    {"id": "yooma", "name": "YOOMA.SU", "url": "https://yooma.su/ru", "note": "Паблики. Часть серверов пускает только через их лаунчер", "pages": [
        (name, f"https://yooma.su/ru/servers/{page}") for name, page in
        (("Паблик", "public"), ("AWP", "awp"), ("5 на 5", "5x5"), ("Арена", "arena"), ("Маньяк", "maniac"), ("Джейл", "jail"))]},
    {"id": "warmup", "name": "WarmupServer", "url": "https://warmupserver.net", "note": "Чистый DM без скинов и заданий",
     "pages": [("Карта серверов", "https://warmupserver.net/servers/map")]},
    {"id": "pride", "name": "PRIDECS2", "url": "https://pridecs2.ru", "note": "Паблик, AWP и необычные режимы", "pages": []},
    {"id": "cs2kz", "name": "CS2KZ", "url": "https://cs2kz.org", "note": "KZ со всего мира. Скопируйте IP, и сверху появится кнопка входа", "pages": []},
)
HOST = r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?"
LINK = re.compile(rf"connect[/\s]+\"?({HOST})(?::(\d{{1,5}}))?(?:/([^/\s;\"]+))?", re.I)
PLAIN = re.compile(rf"({HOST}):(\d{{1,5}})")
PASSWORD = re.compile(r"password\s+\"?([^\s;\"]+)", re.I)
APP = re.compile(r"steam://(?:run|rungameid)/(\d+)", re.I)


class ServerError(ValueError):
    pass


def parse(text: str) -> tuple[str, int, str]:
    """Ссылка steam://, строка из консоли или просто IP:порт -> (узел, порт, пароль)."""
    text = unquote(str(text)).strip()[:300]
    game, found = APP.match(text), LINK.search(text)
    if game and game[1] != "730":
        raise ServerError("Это ссылка на другую игру")
    if found:
        host, port, password = found[1], found[2] or 27015, found[3] or ""
    else:
        found = PLAIN.fullmatch(text)
        if not found:
            raise ServerError("Нужен адрес вида 1.2.3.4:27015")
        host, port, password = found[1], found[2], ""
    typed = PASSWORD.search(text)
    if "." not in host or not 0 < int(port) < 65536:
        raise ServerError("Нужен адрес вида 1.2.3.4:27015")
    return host.lower(), int(port), typed[1] if typed else password


def resolve(host: str) -> str:
    """Steam больше не понимает имена серверов, только IP."""
    try:
        return str(ipaddress.IPv4Address(host))
    except ValueError:
        pass
    try:
        return socket.gethostbyname(host)
    except OSError as exc:
        raise ServerError(f"Сервер {host} не найден") from exc


class Servers:
    def __init__(self, store: Store, publish: Callable[[dict], None], clock: Callable[[], float] = time.time):
        self._store, self._publish, self._clock = store, publish, clock

    def _state(self) -> dict:
        return {"own": [], "recent": [], **(self._store.board(BOARD) or {})}

    def _save(self, **values) -> None:
        with self._store.transaction():
            self._store.save_board(BOARD, {**self._state(), **values})

    def view(self) -> dict:
        state = self._state()
        sites = [{**site, "pages": [{"name": name, "url": url} for name, url in site["pages"]]} for site in SITES]
        return {"sites": sites, "own": state["own"], "recent": state["recent"]}

    def connect(self, text: str, launch: bool = True) -> dict:
        """launch: ссылку откроет оверлей на этом компьютере. Иначе её откроет сама страница."""
        host, port, password = parse(text)
        address = f"{host}:{port}"
        url = f"steam://connect/{resolve(host)}:{port}" + (f"/{quote(password, safe='')}" if password else "")
        recent = [{"address": address, "password": password, "at": self._clock()}]
        self._save(recent=(recent + [r for r in self._state()["recent"] if r["address"] != address])[:RECENT])
        event = {"type": "connect", "address": address, "url": url}
        if launch:
            self._publish(event)
        return event

    def forget(self) -> None:
        self._save(recent=[])

    def add_site(self, name: str, url: str) -> None:
        name, url = str(name or "").strip()[:40], str(url or "").strip()[:300]
        if "://" not in url:
            url = f"https://{url}"
        try:
            parts = urlsplit(url)
            good = parts.scheme in ("http", "https") and "." in (parts.hostname or "") and not re.search(r"\s", url) and not parts.username
        except ValueError:
            good = False
        if not good:
            raise ServerError("Нужна ссылка на сайт, например https://site.ru")
        own = self._state()["own"]
        if len(own) >= OWN:
            raise ServerError(f"Своих сайтов может быть не больше {OWN}")
        number = max((site["id"] for site in own), default=0) + 1
        self._save(own=[*own, {"id": number, "name": name or parts.hostname, "url": url}])

    def remove_site(self, number: int) -> None:
        self._save(own=[site for site in self._state()["own"] if site["id"] != number])
