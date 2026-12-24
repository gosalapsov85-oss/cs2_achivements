"""Образцы оформления для меню. Qt рисует только в главном потоке, Flask работает в своих,
поэтому заказы идут через очередь."""
from __future__ import annotations

import queue
import threading
from typing import Callable


class NoPreview(Exception):
    pass


class Previewer:
    def __init__(self) -> None:
        self._jobs: queue.Queue = queue.Queue(maxsize=64)
        self.wake: Callable[[], None] = lambda: None  # будит цикл Qt, чтобы не опрашивать очередь впустую
        self.app = None
        self.painter: Callable[[dict], bytes] | None = None

    def render(self, job: dict) -> bytes:
        if not self.painter:
            raise NoPreview
        done, box = threading.Event(), []
        try:
            self._jobs.put_nowait((job, box, done))
        except queue.Full:
            raise NoPreview from None
        self.wake()
        if not done.wait(3) or not box:
            raise NoPreview
        return box[0]

    def run_pending(self, wait: float = 0) -> None:
        """Вызывается из главного потока."""
        while True:
            try:
                job, box, done = self._jobs.get(timeout=wait) if wait else self._jobs.get_nowait()
            except queue.Empty:
                return
            wait = 0
            try:
                box.append(self.painter(job))
            finally:
                done.set()
