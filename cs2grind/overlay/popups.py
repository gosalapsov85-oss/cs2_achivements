"""Карточки достижений. У каждой редкости своя анимация рамки."""
from __future__ import annotations

import math
import random
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QConicalGradient, QLinearGradient, QPainter, QPainterPath, QPen

from .theme import ACCENT, BG, MUTED, STYLES, TEXT, OverlayWindow, number, text

CARD_W, CARD_H, GAP, PAD = 380, 96, 10, 26
MAX_VISIBLE = 3
SLIDE = 0.35


class Popups(OverlayWindow):
    def __init__(self) -> None:
        super().__init__(click_through=True)
        self._scale, self._seconds, self._from_right = 1.0, 5.0, False
        self._bottom = False
        self._queue: list[dict] = []
        self._cards: list[tuple[float, dict, list]] = []
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._animate)
        self.on_show = lambda style: None

    def apply(self, cfg: dict) -> None:
        self._scale, self._seconds = cfg["scale"], max(1, cfg["popup_seconds"])
        height = MAX_VISIBLE * CARD_H + (MAX_VISIBLE - 1) * GAP + 2 * PAD
        self.setFixedSize(round((CARD_W + 2 * PAD) * self._scale), round(height * self._scale))
        self.setWindowOpacity(cfg["opacity"])
        self._from_right = cfg["popup_position"].endswith("right")
        self._bottom = cfg["popup_position"].startswith("bottom")
        self.place(cfg["popup_position"])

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
        self._cards = [c for c in self._cards if now - c[0] < self._seconds + 2 * SLIDE]
        # По одной карточке за раз, чтобы звуки и анимации не накладывались.
        if self._queue and len(self._cards) < MAX_VISIBLE and (not self._cards or now - self._cards[-1][0] > 0.6):
            card = self._queue.pop(0)
            sparks = [(random.random(), random.random(), random.uniform(.6, 1.6)) for _ in range(22)]
            self._cards.append((now, card, sparks))
            self.show()
            self.on_show(card["style"])
        if not self._cards and not self._queue:
            self.clear()
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self._scale, self._scale)
        now = time.monotonic()
        for index, (start, card, sparks) in enumerate(self._cards):
            age = now - start
            enter = 1 - (1 - min(1, age / SLIDE)) ** 3
            leave = max(0, min(1, (age - SLIDE - self._seconds) / SLIDE))
            shown = enter * (1 - leave)
            shift = (1 - shown) * 90 * (1 if self._from_right else -1)
            slot = MAX_VISIBLE - 1 - index if self._bottom else index
            rect = QRectF(PAD + shift, PAD + slot * (CARD_H + GAP), CARD_W, CARD_H)
            p.setOpacity(shown)
            self._paint_card(p, rect, card, sparks, age)
        p.setOpacity(1)

    def _paint_card(self, p: QPainter, rect: QRectF, card: dict, sparks: list, age: float) -> None:
        style = card["style"]
        hex_color, label = STYLES[style]
        color = QColor(hex_color)

        if style in ("epic", "legendary", "mythic"):  # пульсирующее свечение
            pulse = 0.5 + 0.5 * math.sin(age * (5 if style == "mythic" else 3.5))
            for step in range(1, 6):
                glow = QColor(color)
                glow.setAlpha(int((34 - step * 5) * (0.5 + pulse)))
                p.setPen(QPen(glow, step * 3.2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect, 10, 10)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(BG)
        p.drawRoundedRect(rect, 10, 10)

        path = QPainterPath()
        path.addRoundedRect(rect, 10, 10)
        if style in ("rare", "gold", "platinum", "diamond") and age < 1.3:  # блик при появлении
            x = rect.left() - 80 + (rect.width() + 160) * age / 1.3
            shine = QLinearGradient(x - 50, rect.top(), x + 50, rect.bottom())
            light = QColor(color)
            light.setAlpha(90)
            shine.setColorAt(0, QColor(0, 0, 0, 0))
            shine.setColorAt(0.5, light)
            shine.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillPath(path, QBrush(shine))

        if style in ("legendary", "mythic"):  # бегущий по рамке свет
            gradient = QConicalGradient(rect.center(), -age * (200 if style == "mythic" else 120))
            stops = ["#ff4d5e", "#ffb02e", "#ff4dd2", "#ff4d5e"] if style == "mythic" else [
                hex_color, "#fff3cf", "#8a5a10", hex_color]
            for i, stop in enumerate(stops):
                gradient.setColorAt(i / (len(stops) - 1), QColor(stop))
            p.setPen(QPen(QBrush(gradient), 3))
        else:
            p.setPen(QPen(color, 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 10, 10)

        if style == "mythic":  # искры, поднимающиеся над карточкой
            p.setPen(Qt.PenStyle.NoPen)
            for x, phase, speed in sparks:
                life = (age * speed * 0.6 + phase) % 1
                spark = QColor("#ffb02e" if phase > 0.5 else hex_color)
                spark.setAlphaF((1 - life) * 0.9)
                p.setBrush(spark)
                size = 2.6 * (1 - life) + 0.6
                p.drawEllipse(QPointF(rect.left() + x * rect.width(), rect.bottom() - life * (CARD_H + 22)), size, size)

        self._paint_medal(p, QPointF(rect.left() + 46, rect.center().y()), color, age)
        left, width = rect.left() + 90, rect.width() - 104
        text(p, QRectF(left, rect.top() + 10, width, 18), label, 12, color, True)
        text(p, QRectF(left, rect.top() + 28, width, 26), card["title"], 19, TEXT, True)
        text(p, QRectF(left, rect.top() + 56, width, 18), card["description"], 13, MUTED)
        if card["reward"]:
            text(p, QRectF(left, rect.top() + 9, width, 20), f"+{number(card['reward'])}", 15, ACCENT, True,
                 align=Qt.AlignmentFlag.AlignRight)

    @staticmethod
    def _paint_medal(p: QPainter, center: QPointF, color: QColor, age: float) -> None:
        size = 24 * (1 + 0.25 * math.exp(-age * 5) * math.sin(age * 18))
        path = QPainterPath()
        for i in range(10):
            radius = size if i % 2 == 0 else size * 0.46
            angle = math.pi * i / 5 - math.pi / 2
            point = QPointF(center.x() + radius * math.cos(angle), center.y() + radius * math.sin(angle))
            path.moveTo(point) if i == 0 else path.lineTo(point)
        path.closeSubpath()
        soft = QColor(color)
        soft.setAlpha(60)
        p.setPen(QPen(color, 2, join=Qt.PenJoinStyle.RoundJoin))
        p.setBrush(soft)
        p.drawPath(path)
