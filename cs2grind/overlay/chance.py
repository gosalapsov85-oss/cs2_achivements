"""Шанс победы в матче: появляется после раунда, место запоминается после перетаскивания."""
from __future__ import annotations

import time
from typing import Callable

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPolygonF

from ..chance import DEMO
from .reels import BAD, FACE, LIGHT, MUTED, tone
from .theme import OverlayWindow, advance, font, shape_path

GOOD, US, THEM = "#4fd486", "#ffb224", "#59616f"
COUNT = 1.1  # секунд бежит цифра
WIDTH, HEIGHT = 330, 104
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


class ChanceWindow(OverlayWindow):
    def __init__(self, moved: Callable[[float, float], None]):
        super().__init__(click_through=True)
        self.moved = moved
        self.allowed = self.movable = False
        self._cfg: dict = {}
        self._view: dict | None = None
        self.sample = False  # показываем пробу, а не матч
        self._since = -1e9
        self._drag_from: QPoint | None = None
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._frame)
        self._hide = QTimer(self, singleShot=True)
        self._hide.timeout.connect(self._sync)

    def show_view(self, view: dict | None, demo: bool = False) -> None:
        self._view, self.sample = view, demo
        # Без прошлого значения раунда не было: показываем, только если блок виден всегда.
        self._since = time.monotonic() if view and view["before"] is not None and (demo or self._cfg["enabled"]) else -1e9
        self._sync()

    def apply(self, cfg: dict, movable: bool, smooth: bool) -> None:
        self._cfg = cfg
        self._timer.setInterval(16 if smooth else 33)
        if movable != self.movable:
            self.movable = movable
            self.set_click_through(not movable)
        scale = cfg["size"] / 100
        self.setFixedSize(round(WIDTH * scale), round(HEIGHT * scale))
        if self._drag_from is None:
            self._put()
        self._sync()

    def allow(self, allowed: bool) -> None:
        self.allowed = allowed
        self._sync()

    def _put(self) -> None:
        area = self.area or self.screen().geometry()
        if self._cfg["place"] == "custom":
            self.move(area.left() + round(self._cfg["x"] * max(0, area.width() - self.width())),
                      area.top() + round(self._cfg["y"] * max(0, area.height() - self.height())))
        else:
            self.place(self._cfg["place"], round(area.height() * 0.13))  # ниже счёта и радара
            if not self._cfg["place"].endswith("center"):
                self.move(area.left() + 24 if self._cfg["place"].endswith("left") else area.right() - self.width() - 24, self.y())

    def _left(self) -> float:
        return self._since + max(self._cfg["seconds"], 3) - time.monotonic()

    def _sync(self) -> None:
        if not self._cfg:
            return
        left = self._left()
        always = self._cfg["enabled"] and self._cfg["seconds"] == 0 and self._view
        shown = self.allowed and bool(left > 0 or always or (self.movable and self._cfg["enabled"]))
        if left > 0:
            self._hide.start(round(left * 1000) + 20)
        if shown and time.monotonic() - self._since < COUNT:
            self._timer.start()
        if not shown:
            self._timer.stop()
        if self.isVisible() != shown:
            self.setVisible(shown)
        self.update()

    def _frame(self) -> None:
        if time.monotonic() - self._since >= COUNT:
            self._timer.stop()  # дальше картинка стоит
        self.update()

    # ---------- перетаскивание: F7, как у панели ----------
    def mousePressEvent(self, event) -> None:
        self._drag_from = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, _event) -> None:
        if self._drag_from is None:
            return
        self._drag_from = None
        area = self.area or self.screen().geometry()
        x = (self.x() - area.left()) / max(1, area.width() - self.width())
        y = (self.y() - area.top()) / max(1, area.height() - self.height())
        self.moved(min(1.0, max(0.0, x)), min(1.0, max(0.0, y)))

    def paintEvent(self, _event) -> None:
        view = self._view or (DEMO if self.movable else None)
        if not view:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.width() / WIDTH, self.height() / HEIGHT)
        t = min(1.0, (time.monotonic() - self._since) / COUNT)
        before = view["before"] if view["before"] is not None else view["chance"]
        value = view["chance"] + (before - view["chance"]) * (1 - t) ** 3
        delta = view["chance"] - before
        p.fillPath(shape_path(QRectF(0, 0, WIDTH, HEIGHT), "slanted", 16), tone("#0c0e13", 0.93))
        if self.movable:
            p.fillRect(QRectF(0, 0, 5, HEIGHT), QColor(US))

        text = f"{round(value)}%"
        p.setFont(font(FACE, 68))
        p.setPen(QColor(LIGHT))
        p.drawText(QRectF(16, 4, 150, 66), LEFT, text)
        if delta:
            color = GOOD if delta > 0 else BAD
            x = 16 + advance(FACE, 68, text) + 12
            side = 1 if delta > 0 else -1
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawPolygon(QPolygonF([QPointF(x, 38 + 6 * side), QPointF(x + 14, 38 + 6 * side), QPointF(x + 7, 38 - 6 * side)]))
            p.setFont(font(FACE, 32))
            p.setPen(QColor(color))
            p.drawText(QRectF(x + 19, 18, 60, 40), LEFT, str(abs(delta)))
        p.setFont(font(FACE, 21))
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(150, 8, WIDTH - 172, 26), RIGHT, "Шанс победы")
        p.setFont(font(FACE, 32))
        p.setPen(QColor(LIGHT))
        p.drawText(QRectF(150, 32, WIDTH - 172, 34), RIGHT, f"{view['us']}:{view['them']}")

        bar, split = QRectF(16, 77, WIDTH - 46, 13), (WIDTH - 46) * value / 100
        p.fillRect(bar, QColor(THEM))
        p.fillRect(QRectF(bar.left(), bar.top(), split, bar.height()), QColor(US))
        if delta and t < 1:  # кусок, который только что перешёл
            old = (WIDTH - 46) * before / 100
            p.fillRect(QRectF(bar.left() + min(old, split), bar.top(), abs(old - split), bar.height()), tone(GOOD if delta > 0 else BAD, 1 - t * t))
        p.end()
