"""Очередь событий и единственный поток, который меняет прогресс.

Flask и парсер лога только кладут данные в очередь и сразу возвращаются.
Оверлей и веб-страница подписываются на Bus и никогда не задерживают движок.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Any, Callable

from .config import Config
from .events import Fact
from .rules import Rules
from .storage import Store
from .tracker import Tracker

log = logging.getLogger(__name__)


class Bus:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[queue.Queue] = []

    def subscribe(self) -> queue.Queue:
        channel: queue.Queue = queue.Queue(maxsize=500)
        with self._lock:
            self._subscribers.append(channel)
        return channel

    def unsubscribe(self, channel: queue.Queue) -> None:
        with self._lock:
            if channel in self._subscribers:
                self._subscribers.remove(channel)

    def publish(self, event: dict) -> None:
        with self._lock:
            for channel in self._subscribers:
                try:
                    channel.put_nowait(event)
                except queue.Full:
                    pass  # зависший клиент теряет события, но не тормозит остальных


class Engine(threading.Thread):
    TICK = 0.05

    def __init__(self, config: Config, store: Store):
        super().__init__(name="engine", daemon=True)
        self.bus = Bus()
        self.rules = Rules(config, store, self.bus.publish)
        self.tracker = Tracker(config, self._on_fact)
        self._queue: queue.Queue[tuple[str, Any]] = queue.Queue(maxsize=5000)
        self._last_gsi: float | None = None
        self._stopping = False
        self._changed = False
        self.listeners: list[Callable[[Fact], None]] = []  # ставки: те же факты, что и у правил
        self.watchers: list[Callable[[dict | None], None]] = []  # шанс матча: смотрит на счёт после пакета GSI

    # ---------- вызывается из любых потоков ----------
    def submit(self, kind: str, data: Any = None) -> bool:
        try:
            self._queue.put_nowait((kind, data))
            return True
        except queue.Full:
            log.warning("Очередь переполнена, событие %s пропущено", kind)
            return False

    def stop(self) -> None:
        self._stopping = True
        if self.is_alive():
            self.join(timeout=3)

    def match(self) -> dict | None:
        return self.tracker.match_info(time.monotonic())

    def snapshot(self) -> dict:
        tracker = self.tracker
        return {
            **self.rules.snapshot(),
            "status": {
                "gsi": self._last_gsi is not None and time.monotonic() - self._last_gsi < 60,
                "log": tracker.log_online,
                "killfeed": tracker.log_killfeed,
                "in_match": tracker.in_match,
                "map": tracker.map_name,
                "player": tracker.name,
                "rewards": self.rules.mode.kind,
            },
        }

    # ---------- поток движка ----------
    def run(self) -> None:
        while not (self._stopping and self._queue.empty()):
            try:
                item = self._queue.get(timeout=self.TICK)
            except queue.Empty:
                item = None
            try:
                self._changed = False
                if item:
                    self._process(*item)
                self.tracker.tick(time.monotonic())
                if self._changed:
                    self.bus.publish({"type": "state"})
            except Exception:
                log.exception("Ошибка обработки события")

    def _process(self, kind: str, data: Any) -> None:
        now = time.monotonic()
        if kind == "gsi":
            before = self._status()
            self._last_gsi = now
            self.tracker.on_gsi(data, now)
            for watcher in self.watchers:
                watcher(self.tracker.match_info(now))
            self._changed |= before != self._status()
        elif kind == "log":
            before = self._status()
            self.tracker.on_log(data, now)
            self._changed |= before != self._status()
        elif kind == "fact":
            self._on_fact(data, game=False)
        elif kind == "mission":
            self.rules.give_mission()
            self.rules.flush()
            self._changed = True
        elif kind == "publish":
            self.bus.publish(data)
        elif kind == "new_session":
            self.rules.new_session()
            self._changed = True
        elif kind == "unban":
            self.rules.lift_ban()
            self._changed = True
        elif kind == "ban":  # только кнопка debug
            with self.rules.store.transaction():
                self.rules.start_ban("Проверка без игры")
            self.rules.flush()
            self._changed = True
        elif kind == "reset":
            self.rules.reset()
            self._changed = True

    def _status(self) -> tuple:
        t = self.tracker
        return self._last_gsi is not None, t.log_online, t.log_killfeed, t.map_name, t.name

    def _on_fact(self, fact: Fact, game: bool = True) -> None:
        self.rules.handle(fact, time.monotonic() if game else None)
        for listener in self.listeners:
            listener(fact)
        self._changed = True
