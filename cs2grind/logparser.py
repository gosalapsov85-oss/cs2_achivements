"""Чтение и разбор console.log (параметр запуска -condebug).

Поддерживаются два формата:

1. Подробный (серверный лог; виден на локальном сервере с включённым `log on`):
   "Nick<3><[U:1:123]><CT>" [1 2 3] killed "Enemy<4><BOT><TERRORIST>" [4 5 6] with "awp" (noscope headshot)
2. Короткий, без модификаторов:
   Nick killed Enemy with awp.

ВАЖНО: клиент CS2 на официальных серверах может не писать киллфид в console.log вовсе.
Поэтому лог только уточняет данные GSI, а не заменяет их (см. tracker.py).
"""
from __future__ import annotations

import logging
import os
import re
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

STEAM64_BASE = 76561197960265728
MAX_READ = 1024 * 1024

_MARKS = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")
_PREFIX = re.compile(
    r"^(?:L\s+)?(?:\d{1,2}/\d{1,2}(?:/\d{4})?(?:\s+-)?\s+\d{1,2}:\d{2}:\d{2}(?:\.\d+)?\s*(?:[:-]\s+)?)?"
)
_PLAYER = r'"(?P<{0}>.*?)<(?P<{0}_uid>\d+)><(?P<{0}_id>[^<>]*)><(?P<{0}_team>[^<>]*)>"'
_POS = r"(?:\s+\[[^\]]*\])?"
# Все выражения привязаны к началу строки, иначе засчитается цитата киллфида в чате.
_RICH_KILL = re.compile(
    "^" + _PLAYER.format("a") + _POS + r"\s+killed\s+" + _PLAYER.format("v") + _POS
    + r'\s+with\s+"(?P<weapon>\w+)"(?:\s+\((?P<flags>[^)]*)\))?'
)
_RICH_ACTION = re.compile("^" + _PLAYER.format("a") + _POS + r'\s+triggered\s+"(?P<action>\w+)"')
_SIMPLE_KILL = re.compile(
    r"^(?P<a>.{1,64}?) killed (?P<v>.{1,64}?) with (?P<weapon>\w+)\.?(?:\s+\((?P<flags>[^)]*)\))?$"
)

_FLAG_ALIASES = {
    "noscope": "noscope",
    "attackerblind": "blind", "blind": "blind",
    "throughsmoke": "smoke", "thrusmoke": "smoke",
    "penetrated": "penetrated", "wallbang": "penetrated",
}


@dataclass
class Player:
    name: str
    steamid: str = ""
    team: str = ""  # "CT", "T" или "" для короткого формата


@dataclass
class LogKill:
    attacker: Player
    victim: Player
    weapon: str
    headshot: bool = False
    flags: set[str] = field(default_factory=set)
    rich: bool = False


@dataclass
class LogAction:
    player: Player
    action: str  # "plant" или "defuse"


@dataclass
class LogStatus:
    online: bool


def to_steam64(value: str) -> str:
    """[U:1:123] из лога -> SteamID64, который присылает GSI."""
    match = re.fullmatch(r"\[U:1:(\d+)\]", value)
    return str(STEAM64_BASE + int(match.group(1))) if match else ("" if value == "BOT" else value)


def _player(match: re.Match, key: str) -> Player:
    team = {"CT": "CT", "TERRORIST": "T", "T": "T"}.get(match[f"{key}_team"], "")
    return Player(match[key], to_steam64(match[f"{key}_id"]), team)


def _flags(raw: str | None) -> tuple[bool, set[str]]:
    words = re.split(r"[\s,]+", (raw or "").lower())
    return "headshot" in words, {_FLAG_ALIASES[w] for w in words if w in _FLAG_ALIASES}


def parse_line(line: str) -> LogKill | LogAction | None:
    if " killed " not in line and " triggered " not in line:
        return None
    text = _PREFIX.sub("", _MARKS.sub("", line).strip(), count=1)
    if match := _RICH_KILL.match(text):
        headshot, flags = _flags(match["flags"])
        return LogKill(_player(match, "a"), _player(match, "v"), match["weapon"], headshot, flags, True)
    if match := _RICH_ACTION.match(text):
        action = {"Planted_The_Bomb": "plant", "Defused_The_Bomb": "defuse"}.get(match["action"])
        return LogAction(_player(match, "a"), action) if action else None
    if match := _SIMPLE_KILL.match(text):
        # "[ALL] Nick: я killed Bob with awp" — это чат, а не киллфид.
        if text.startswith('"') or ": " in match["a"]:
            return None
        headshot, flags = _flags(match["flags"])
        return LogKill(Player(match["a"]), Player(match["v"]), match["weapon"], headshot, flags, bool(flags))
    return None


def find_console_log() -> Path | None:
    """Ищет CS2 во всех библиотеках Steam. Сам console.log может ещё не существовать."""
    roots: list[Path] = []
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                roots.append(Path(winreg.QueryValueEx(key, "SteamPath")[0]))
        except OSError:
            pass
        roots.append(Path(r"C:\Program Files (x86)\Steam"))
    else:
        roots += [Path.home() / ".steam/steam", Path.home() / ".local/share/Steam"]
    libraries = list(roots)
    for root in roots:
        try:
            text = (root / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        libraries += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', text)]
    for library in libraries:
        folder = library / "steamapps/common/Counter-Strike Global Offensive/game/csgo"
        if folder.is_dir():
            return folder / "console.log"
    return None


class LogTailer(threading.Thread):
    """Фоновый поток: отдаёт в callback только новые строки.

    Файл открывается заново на каждом опросе: постоянный дескриптор в Windows
    мешал бы игре удалить или пересоздать лог при запуске.
    """

    def __init__(self, get_path: Callable[[], Path | None], callback: Callable, poll: float = 0.1):
        super().__init__(name="console-log", daemon=True)
        self._get_path = get_path
        self._callback = callback
        self._poll = max(poll, 0.02)
        self._stop_event = threading.Event()
        self._path: Path | None = None
        self._pos: int | None = None
        self._inode = 0
        self._partial = b""
        self._online: bool | None = None

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.poll_once()
            except OSError as exc:
                log.debug("console.log недоступен: %s", exc)
                self._set_online(False)
            except Exception:
                log.exception("Ошибка чтения console.log")
            self._stop_event.wait(self._poll)

    def _set_online(self, online: bool) -> None:
        if online != self._online:
            self._online = online
            log.info("console.log: %s", f"читаю {self._path}" if online else "файл не найден, жду")
            self._callback(LogStatus(online))

    def poll_once(self) -> None:
        path = self._get_path()
        if path != self._path:
            self._path, self._pos, self._partial = path, None, b""
        try:
            stat = os.stat(path) if path else None
        except FileNotFoundError:
            stat = None
        if stat is None:
            self._pos = 0  # файл появится позже: тогда читаем с начала
            self._set_online(False)
            return
        if self._pos is None:  # лог уже был до нас: старые матчи не засчитываем
            self._pos, self._inode = stat.st_size, stat.st_ino
        elif stat.st_size < self._pos or (self._inode and stat.st_ino != self._inode):
            self._pos, self._partial = 0, b""
        self._inode = stat.st_ino
        self._set_online(True)
        while stat.st_size > self._pos:
            with open(path, "rb") as file:
                file.seek(self._pos)
                chunk = file.read(MAX_READ)
            if not chunk:
                break
            self._pos += len(chunk)
            *lines, self._partial = (self._partial + chunk).split(b"\n")
            for raw in lines:
                if event := parse_line(raw.decode("utf-8", errors="replace")):
                    self._callback(event)
