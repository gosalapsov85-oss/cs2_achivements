"""Окно мини-панели: анимации, перетаскивание, место на экране."""
from __future__ import annotations

import time

from PyQt6.QtCore import QPoint, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter

from ..money import money
from .paint_hud import HudPainter, ban_left
from .theme import OverlayWindow

FLOAT_GAP = 0.7  # начисления идут друг за другом и не накладываются


class Hud(OverlayWindow):
    dragged = pyqtSignal(QPoint)

    def __init__(self, click_through: bool):
        super().__init__(click_through)
        self._cfg: dict = {}
        self._look: dict = {}
        self._painter: HudPainter | None = None
        self._state: dict = {}
        self._shown_balance: float | None = None
        self._floats: list[tuple[float, int, str]] = []
        self._float_top = 0
        self._drag_from: QPoint | None = None
        self.movable = not click_through
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._animate)
        self._clock = QTimer(self, interval=20000)  # блок «Часы»
        self._clock.timeout.connect(self._tick)

    def apply(self, cfg: dict, look: dict) -> None:
        self._cfg, self._look = cfg, look
        self.setWindowOpacity(cfg["opacity"])
        self._set_clock()
        self._refresh()

    def _set_clock(self) -> None:
        """Раз в секунду, пока идёт отсчёт паузы; редко, если на панели часы."""
        ban = ban_left(self._state)
        if ban or "clock" in self._look.get("blocks", ()):
            step = 1000 if ban else 20000
            if self._clock.interval() != step or not self._clock.isActive():
                self._clock.start(step)
        else:
            self._clock.stop()

    def set_state(self, state: dict) -> None:
        self._state = state
        self._set_clock()
        if self._shown_balance is None or state["balance"] < self._shown_balance or not self._look.get("count_up", True):
            self._shown_balance = state["balance"]
        self._refresh()
        self._timer.start()

    def _tick(self) -> None:
        self._set_clock()
        self._refresh()

    def _refresh(self) -> None:
        """Размер окна зависит от блоков, текста и того, есть ли сейчас задание."""
        if not self._look:
            return
        self._painter = HudPainter(self._look, self._state)
        scale, size = self._cfg["scale"], self._painter.size
        self.setFixedSize(max(1, round(size.width() * scale)), max(1, round(size.height() * scale)))
        if self._drag_from is None:
            if self._cfg["position"] == "custom":
                self.move(self._cfg["x"], self._cfg["y"])
            else:
                self.place(self._cfg["position"], self._cfg["margin"])
        self.update()

    def _hidden_now(self) -> bool:
        return self._look.get("only_match", False) and not self.movable and not self._state.get("status", {}).get("in_match")

    def add_credit(self, amount: int, reason: str) -> None:
        if not amount:
            return
        now = time.monotonic()
        if self._floats and self._floats[-1][0] > now and (self._floats[-1][1] > 0) == (amount > 0):
            # Последняя строка ещё не показана: складываем, иначе за эйс накопится очередь.
            start, total, label = self._floats[-1]
            bigger = abs(amount) > self._float_top
            self._floats[-1] = (start, money(total + amount), reason if bigger else label)
            self._float_top = max(self._float_top, abs(amount))
            return
        self._float_top = abs(amount)
        start = max(now, self._floats[-1][0] + FLOAT_GAP) if self._floats else now
        self._floats.append((start, amount, reason))
        self._timer.start()

    def _animate(self) -> None:
        now, seconds = time.monotonic(), self._look.get("credit_seconds", 1.6)
        self._floats = [f for f in self._floats if now - f[0] < seconds]
        target = self._state.get("balance", 0)
        if self._shown_balance is not None:
            gap = target - self._shown_balance
            self._shown_balance = target if abs(gap) < 1 else self._shown_balance + gap * 0.12
        if not self._floats and self._shown_balance in (None, target):
            self._timer.stop()  # в покое оверлей не тратит процессор
        self.update()

    # ---------- перетаскивание (когда click-through выключен) ----------
    def mousePressEvent(self, event) -> None:
        self._drag_from = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_from is not None:
            self._drag_from = None
            self.dragged.emit(self.pos())

    def paintEvent(self, _event) -> None:
        if not self._painter or self._hidden_now():
            return
        p = QPainter(self)
        p.scale(self._cfg["scale"], self._cfg["scale"])
        now, credit = time.monotonic(), None
        if started := [f for f in self._floats if f[0] <= now]:
            start, amount, reason = started[-1]
            credit = (amount, reason, min(1.0, (now - start) / self._look["credit_seconds"]))
        self._painter.paint(p, self._shown_balance or 0, credit, self.movable)
        p.end()  # HudPainter хранит ссылку на p, сам он к концу кадра не закроется
