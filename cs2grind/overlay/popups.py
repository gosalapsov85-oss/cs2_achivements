"""Окно карточек: очередь и время показа."""
from __future__ import annotations

import time

from PyQt6.QtCore import QPointF, QRectF, QTimer
from PyQt6.QtGui import QPainter

from .paint_card import LEAVE, CardPainter, card_size, make_shards
from .theme import OverlayWindow

PAD = 56  # место для осколков


class Popups(OverlayWindow):
    def __init__(self) -> None:
        super().__init__(click_through=True)
        self._scale, self._seconds, self._bottom = 1.0, 5.0, False
        self._look: dict = {}
        self._queue: list[dict] = []
        self._cards: list[tuple[float, dict, list]] = []
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._animate)
        self.on_show = lambda sound: None

    def apply(self, cfg: dict, look: dict) -> None:
        self._look, self._scale, self._seconds = look, cfg["popup_scale"], max(1, cfg["popup_seconds"])
        size, count = card_size(look), look["max_visible"]
        height = count * size.height() + (count - 1) * look["gap"] + 2 * PAD
        self.setFixedSize(round((size.width() + 2 * PAD) * self._scale), round(height * self._scale))
        self.setWindowOpacity(cfg["opacity"])
        self._bottom = cfg["popup_position"].startswith("bottom")
        self.place(cfg["popup_position"], round(cfg["margin"] - PAD * self._scale))
        self.update()

    def push(self, card: dict) -> None:
        self._queue.append(card)
        self._timer.start()
        self._animate()

    def clear(self) -> None:
        self._queue.clear()
        self._cards.clear()
        self._timer.stop()
        self.hide()

    def _animate(self) -> None:
        now = time.monotonic()
        self._cards = [c for c in self._cards if now - c[0] < self._seconds + LEAVE]
        # По одной карточке за раз, чтобы звуки и анимации не накладывались.
        if self._queue and len(self._cards) < self._look["max_visible"] and (not self._cards or now - self._cards[-1][0] > 0.7):
            card = self._queue.pop(0)
            self._cards.append((now, card, make_shards(self._look, card["style"])))
            self.show()
            self.on_show(card.get("sound", card["style"]))
        if not self._cards and not self._queue:
            self.clear()
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.scale(self._scale, self._scale)
        now, size, step = time.monotonic(), card_size(self._look), card_size(self._look).height() + self._look["gap"]
        for index, (start, card, shards) in enumerate(self._cards):
            slot = self._look["max_visible"] - 1 - index if self._bottom else index
            CardPainter(p, self._look, card, now - start, self._seconds).paint(
                QRectF(QPointF(PAD, PAD + slot * step), size), shards)
        p.end()
