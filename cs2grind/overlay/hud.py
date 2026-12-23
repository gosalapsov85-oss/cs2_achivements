"""Мини-панель: баланс с начислениями, K/D, стрик, ближайшее достижение, задание."""
from __future__ import annotations

import time

from PyQt6.QtCore import QPoint, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen

from .theme import (
    ACCENTS, BAD, BG, GOOD, INK, MUTED, TEXT, TRACK, OverlayWindow, font, icon, number, slanted, text,
)

WIDTH = 300
BALANCE, STATS, PROGRESS, MISSION = 46, 34, 46, 56  # высота строк
GAP = 3
FLOAT_SECONDS = 1.6
FLOAT_GAP = 0.7  # начисления идут друг за другом и не накладываются


class Hud(OverlayWindow):
    dragged = pyqtSignal(QPoint)

    def __init__(self, click_through: bool):
        super().__init__(click_through)
        self._cfg: dict = {}
        self._scale = 1.0
        self._accent = QColor(ACCENTS["amber"])
        self._state: dict = {}
        self._shown_balance: float | None = None
        self._floats: list[tuple[float, int, str]] = []
        self._float_top = 0
        self._drag_from: QPoint | None = None
        self.movable = not click_through
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._animate)

    def apply(self, cfg: dict) -> None:
        self._cfg, self._scale = cfg, cfg["scale"]
        self._accent = QColor(ACCENTS.get(cfg["accent"], ACCENTS["amber"]))
        self.setWindowOpacity(cfg["opacity"])
        self._fit()
        self.update()

    def set_state(self, state: dict) -> None:
        self._state = state
        if self._shown_balance is None or state["balance"] < self._shown_balance:
            self._shown_balance = state["balance"]
        self._fit()
        self._timer.start()
        self.update()

    def _rows(self) -> list[tuple[str, int]]:
        show = self._cfg.get("show", {})
        rows = []
        if show.get("balance"):
            rows.append(("balance", BALANCE))
        if show.get("kd") or show.get("streak"):
            rows.append(("stats", STATS))
        if show.get("mission") and self._state.get("mission"):
            rows.append(("mission", MISSION))
        if show.get("progress") and self._state.get("nearest"):
            rows.append(("progress", PROGRESS))
        return rows

    def _fit(self) -> None:
        """Высота окна зависит от того, что включено и есть ли сейчас задание."""
        if not self._cfg:
            return
        height = max(GAP, sum(h + GAP for _, h in self._rows()))
        self.setFixedSize(round(WIDTH * self._scale), round(height * self._scale))
        if self._drag_from is not None:
            return
        if self._cfg["position"] == "custom":
            self.move(self._cfg["x"], self._cfg["y"])
        else:
            self.place(self._cfg["position"])

    def add_credit(self, amount: int, reason: str) -> None:
        if not amount:
            return
        now = time.monotonic()
        if self._floats and self._floats[-1][0] > now and (self._floats[-1][1] > 0) == (amount > 0):
            # Последняя строка ещё не показана: складываем, иначе за эйс накопится очередь.
            start, total, label = self._floats[-1]
            bigger = abs(amount) > self._float_top
            self._floats[-1] = (start, total + amount, reason if bigger else label)
            self._float_top = max(self._float_top, abs(amount))
            return
        self._float_top = abs(amount)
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
        y = 0.0
        for name, height in self._rows():
            getattr(self, f"_paint_{name}")(p, QRectF(0, y, WIDTH, height))
            y += height + GAP
        if self.movable:  # видно, что панель можно взять мышью
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(self._accent, 2, Qt.PenStyle.DashLine))
            p.drawRect(QRectF(1, 1, WIDTH - 2, max(2.0, y - GAP - 2)))

    @staticmethod
    def _back(p: QPainter, row: QRectF, color: QColor = BG, cut: float = 10) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPolygon(slanted(row, cut))

    def _paint_balance(self, p: QPainter, row: QRectF) -> None:
        value = number(round(self._shown_balance or 0))
        p.setFont(font(36, display=True))
        plate = QRectF(row.left(), row.top(), 62 + p.fontMetrics().horizontalAdvance(value), row.height())
        self._paint_float(p, row, plate.right())
        self._back(p, plate, self._accent, 14)
        icon(p, QRectF(12, row.top() + 11, 25, 25), "two-coins", INK)
        text(p, QRectF(44, row.top(), 240, row.height()), value, 36, INK, display=True)

    def _paint_float(self, p: QPainter, row: QRectF, left: float) -> None:
        """Начисление выезжает из-под плашки с балансом."""
        now = time.monotonic()
        current = [f for f in self._floats if f[0] <= now]
        if not current:
            return
        start, amount, reason = current[-1]
        age = (now - start) / FLOAT_SECONDS
        shown = min(1.0, age * 9) * min(1.0, (1 - age) * 7)
        shown = 1 - (1 - max(0.0, shown)) ** 2
        room = WIDTH - left + 14
        p.save()
        p.setClipRect(QRectF(left - 14, row.top(), room, row.height()))
        p.translate(-(1 - shown) * room, 0)
        self._back(p, QRectF(left - 14, row.top(), room, row.height()))
        inner = QRectF(left + 6, row.top() + 3, WIDTH - left - 18, 24)
        text(p, inner, f"{'+' if amount > 0 else '−'}{number(abs(amount))}", 25, GOOD if amount > 0 else BAD, display=True)
        text(p, QRectF(inner.left(), row.top() + 25, inner.width(), 17), reason, 12.5, TEXT)
        p.restore()

    def _paint_stats(self, p: QPainter, row: QRectF) -> None:
        self._back(p, row)
        show, session = self._cfg["show"], self._state.get("session", {})
        x = 14.0
        if show["kd"]:
            kills, deaths = session.get("kills", 0), session.get("deaths", 0)
            x += text(p, QRectF(x, row.top(), 40, row.height()), "K/D", 14, MUTED) + 8
            x += text(p, QRectF(x, row.top(), 90, row.height()), f"{kills} / {deaths}", 21, TEXT, display=True) + 9
            x += text(p, QRectF(x, row.top(), 60, row.height()), f"{kills / max(deaths, 1):.2f}", 14, MUTED) + 22
        if show["streak"]:
            x += text(p, QRectF(x, row.top(), 60, row.height()), "Стрик", 14, MUTED) + 8
            streak = session.get("streak", 0)
            text(p, QRectF(x, row.top(), 50, row.height()), str(streak), 21,
                 self._accent if streak >= 5 else TEXT, display=True)

    def _paint_progress(self, p: QPainter, row: QRectF) -> None:
        nearest = self._state["nearest"]
        self._back(p, row)
        icon(p, QRectF(12, row.top() + 9, 28, 28), nearest["icon"], MUTED)
        self._paint_task(p, row, nearest["title"], f"{number(nearest['value'])} / {number(nearest['target'])}",
                         nearest["progress"], TEXT)

    def _paint_mission(self, p: QPainter, row: QRectF) -> None:
        mission = self._state["mission"]
        self._back(p, row)
        icon(p, QRectF(11, row.top() + 13, 30, 30), "on-target", self._accent)
        text(p, QRectF(50, row.top() + 5, WIDTH - 68, 16),
             f"Задание {mission['scope_label']}, +{number(mission['reward'])}", 12.5, self._accent, True)
        self._paint_task(p, row.adjusted(0, 13, 0, 0), mission["title"], f"{mission['progress']} / {mission['target']}",
                         mission["progress"] / max(1, mission["target"]), TEXT)

    def _paint_task(self, p: QPainter, row: QRectF, title: str, count: str, progress: float, color: QColor) -> None:
        line = QRectF(50, row.top() + 7, WIDTH - 68, 19)
        used = text(p, line, count, 14, MUTED, align=Qt.AlignmentFlag.AlignRight)
        text(p, line.adjusted(0, 0, -used - 10, 0), title, 19, color, display=True)
        bar = QRectF(50, row.top() + 30, WIDTH - 72, 6)
        self._back(p, bar, TRACK, 3)
        if progress > 0:
            bar.setWidth(max(7, bar.width() * min(1, progress)))
            self._back(p, bar, self._accent, 3)
