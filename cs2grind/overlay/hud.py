"""HUD: баланс, K/D, стрик, ближайшая ачивка и всплывающие «+40»."""
from __future__ import annotations

import time

from PyQt6.QtCore import QPoint, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen

from .theme import ACCENT, BG, GOOD, MUTED, TEXT, OverlayWindow, number, text

WIDTH, HEIGHT = 300, 200
FLOAT_AREA = 64       # место над панелью, где всплывают начисления
FLOAT_SECONDS = 1.3
FLOAT_GAP = 0.6        # строки идут друг за другом и не накладываются


class Hud(OverlayWindow):
    dragged = pyqtSignal(QPoint)

    def __init__(self, click_through: bool):
        super().__init__(click_through)
        self._scale = 1.0
        self._state: dict = {}
        self._shown_balance: float | None = None
        self._floats: list[tuple[float, int, str]] = []
        self._float_top = 0
        self._drag_from: QPoint | None = None
        self.movable = not click_through
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._animate)

    def apply(self, cfg: dict) -> None:
        self._scale = cfg["scale"]
        self.setFixedSize(round(WIDTH * self._scale), round(HEIGHT * self._scale))
        self.setWindowOpacity(cfg["opacity"])
        if cfg["position"] == "custom":
            self.move(cfg["x"], cfg["y"])
        else:
            self.place(cfg["position"])
        self.update()

    def set_state(self, state: dict) -> None:
        self._state = state
        if self._shown_balance is None or state["balance"] < self._shown_balance:
            self._shown_balance = state["balance"]
        self._timer.start()
        self.update()

    def add_credit(self, amount: int, reason: str) -> None:
        now = time.monotonic()
        if self._floats and self._floats[-1][0] > now:
            # Последняя строка ещё не показана: складываем, иначе за эйс накопится очередь.
            start, total, label = self._floats[-1]
            top = max(self._float_top, amount)
            self._floats[-1] = (start, total + amount, reason if amount > self._float_top else label)
            self._float_top = top
            return
        self._float_top = amount
        start = max(now, self._floats[-1][0] + FLOAT_GAP) if self._floats else now
        self._floats.append((start, amount, reason))
        self._timer.start()

    def _animate(self) -> None:
        now = time.monotonic()
        self._floats = [f for f in self._floats if now - f[0] < FLOAT_SECONDS]
        target = self._state.get("balance", 0)
        if self._shown_balance is not None:
            gap = target - self._shown_balance
            self._shown_balance = target if abs(gap) < 1 else self._shown_balance + gap * 0.12
        if not self._floats and self._shown_balance in (None, target):
            self._timer.stop()  # в покое оверлей не тратит процессор
        self.update()

    # ---------- перетаскивание (когда click-through выключен) ----------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_from = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_from is not None:
            self._drag_from = None
            self.dragged.emit(self.pos())

    # ---------- отрисовка ----------
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self._scale, self._scale)
        panel = QRectF(1, FLOAT_AREA, WIDTH - 2, HEIGHT - FLOAT_AREA - 1)
        p.setBrush(BG)
        p.setPen(QPen(ACCENT, 1.5, Qt.PenStyle.DashLine) if self.movable else Qt.PenStyle.NoPen)
        p.drawRoundedRect(panel, 8, 8)

        left, top, width = 16, panel.top(), WIDTH - 32
        text(p, QRectF(left, top + 9, width, 34), number(round(self._shown_balance or 0)), 28, ACCENT, True)
        used = p.fontMetrics().horizontalAdvance(number(round(self._shown_balance or 0)))
        text(p, QRectF(left + used + 8, top + 16, 90, 24), "кредитов", 13, MUTED)

        session = self._state.get("session", {})
        kills, deaths = session.get("kills", 0), session.get("deaths", 0)
        text(p, QRectF(left, top + 48, 170, 20), f"K/D  {kills} / {deaths}   ({kills / max(deaths, 1):.2f})", 14, TEXT)
        text(p, QRectF(left, top + 48, width, 20), f"Стрик {session.get('streak', 0)}", 14, TEXT,
             align=Qt.AlignmentFlag.AlignRight)

        nearest = self._state.get("nearest")
        if nearest:
            text(p, QRectF(left, top + 78, width - 90, 18), nearest["title"], 13, MUTED)
            text(p, QRectF(left, top + 78, width, 18), f"{number(nearest['value'])} / {number(nearest['target'])}",
                 13, MUTED, align=Qt.AlignmentFlag.AlignRight)
            bar = QRectF(left, top + 104, width, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 30))
            p.drawRoundedRect(bar, 3, 3)
            if nearest["progress"] > 0:
                bar.setWidth(max(6, width * nearest["progress"]))
                p.setBrush(ACCENT)
                p.drawRoundedRect(bar, 3, 3)
        elif self._state:
            text(p, QRectF(left, top + 84, width, 20), "Все уровни получены", 13, MUTED)
        self._paint_floats(p)

    def _paint_floats(self, p: QPainter) -> None:
        now = time.monotonic()
        for start, amount, reason in self._floats:
            age = (now - start) / FLOAT_SECONDS
            if age < 0:
                continue
            fade = max(0.0, min(1, age * 8) * min(1, (1 - age) * 2.5))
            y = FLOAT_AREA - 20 - age * 42
            # Тёмная подложка: светлый текст должен читаться и на небе Dust 2.
            for dx, dy, color in ((1, 1, QColor(0, 0, 0)), (0, 0, GOOD)):
                color = QColor(color)
                color.setAlphaF(fade)
                text(p, QRectF(16 + dx, y + dy, WIDTH - 32, 22), f"+{amount}  {reason}", 16, color, True)
