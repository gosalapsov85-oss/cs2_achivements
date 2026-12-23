"""Карточки достижений и заданий. Чем реже награда, тем громче её появление."""
from __future__ import annotations

import math
import random
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPolygonF

from .theme import ACCENTS, BG, INK, MARGIN, MUTED, STYLES, TEXT, OverlayWindow, icon, number, slanted, text

CARD_W, CARD_H, GAP, PAD = 430, 92, 10, 56  # PAD: место для осколков
ART = 96
MAX_VISIBLE = 3
LEAVE = 0.3
SHARDS = {"epic": 18, "platinum": 14, "diamond": 22, "legendary": 34, "mythic": 60}
SHINE = {"silver", "gold", "platinum", "diamond", "rare", "epic", "legendary", "mythic"}
RAYS = {"diamond", "legendary", "mythic"}


def _ease(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 1 - (1 - value) ** 3


class Popups(OverlayWindow):
    def __init__(self) -> None:
        super().__init__(click_through=True)
        self._scale, self._seconds, self._bottom = 1.0, 5.0, False
        self._accent = ACCENTS["amber"]
        self._queue: list[dict] = []
        self._cards: list[tuple[float, dict, list]] = []
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._animate)
        self.on_show = lambda sound: None

    def apply(self, cfg: dict) -> None:
        self._scale, self._seconds = cfg["scale"], max(1, cfg["popup_seconds"])
        self._accent = ACCENTS.get(cfg["accent"], ACCENTS["amber"])
        height = MAX_VISIBLE * CARD_H + (MAX_VISIBLE - 1) * GAP + 2 * PAD
        self.setFixedSize(round((CARD_W + 2 * PAD) * self._scale), round(height * self._scale))
        self.setWindowOpacity(cfg["opacity"])
        self._bottom = cfg["popup_position"].startswith("bottom")
        self.place(cfg["popup_position"], round(MARGIN - PAD * self._scale))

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
        if self._queue and len(self._cards) < MAX_VISIBLE and (not self._cards or now - self._cards[-1][0] > 0.7):
            card = self._queue.pop(0)
            # угол, скорость, размер, вращение
            shards = [(random.uniform(0, math.tau), random.uniform(120, 420), random.uniform(3, 9), random.uniform(-9, 9))
                      for _ in range(SHARDS.get(card["style"], 0))]
            self._cards.append((now, card, shards))
            self.show()
            self.on_show(card.get("sound", card["style"]))
        if not self._cards and not self._queue:
            self.clear()
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self._scale, self._scale)
        now = time.monotonic()
        for index, (start, card, shards) in enumerate(self._cards):
            age = now - start
            slot = MAX_VISIBLE - 1 - index if self._bottom else index
            rect = QRectF(PAD, PAD + slot * (CARD_H + GAP), CARD_W, CARD_H)
            p.save()
            p.setOpacity(1 - _ease((age - self._seconds) / LEAVE))
            if card["style"] == "mythic" and age < 0.45:  # удар
                force = (0.45 - age) * 22
                p.translate(math.sin(age * 90) * force, math.cos(age * 70) * force * 0.6)
            self._paint_card(p, rect, card, age)
            self._paint_shards(p, QPointF(rect.left() + ART / 2, rect.center().y()), card, shards, age)
            p.restore()

    def _paint_card(self, p: QPainter, rect: QRectF, card: dict, age: float) -> None:
        style = card["style"]
        hex_color, label = STYLES.get(style, (self._accent, ""))
        color, label = QColor(hex_color), card.get("label", label)
        art = QRectF(rect.left(), rect.top(), ART, rect.height())

        # Тело карточки раскрывается вправо из-под иконки.
        opened = _ease((age - 0.16) / 0.38)
        if opened > 0:
            body = QRectF(rect.left() + 20, rect.top(), (rect.width() - 20) * opened, rect.height())
            shape = QPainterPath()
            shape.addPolygon(slanted(body, 16))
            shape.closeSubpath()
            p.save()
            p.setClipPath(shape)
            p.fillRect(rect, BG)
            if style == "mythic":
                p.fillRect(rect, QColor(120, 18, 26, 190))
                self._paint_rays(p, art.center(), QColor(255, 120, 90, 60), age, 520)
            if style in SHINE and 0.35 < age < 1.15:
                self._paint_shine(p, rect, color, (age - 0.35) / 0.8)
            left, width = art.right() + 16, rect.right() - art.right() - 40
            if card.get("reward"):
                value = number(round(card["reward"] * _ease((age - 0.3) / 0.7)))
                used = text(p, QRectF(left, rect.top() + 9, width, 34), f"+{value}", 34, color if style != "mythic" else TEXT,
                            align=Qt.AlignmentFlag.AlignRight, display=True) + 12
            else:
                used = 0
            soft = TEXT if style == "mythic" else color
            text(p, QRectF(left, rect.top() + 11, width - used, 17), label, 13.5, soft, True)
            text(p, QRectF(left, rect.top() + 29, width - used, 30), card["title"],
                 28, TEXT, display=True)
            text(p, QRectF(left, rect.top() + 62, width, 18), card["description"], 14,
                 TEXT if style == "mythic" else MUTED)
            p.restore()

        # Плашка с иконкой впечатывается с отскоком.
        hit = min(1.0, age / 0.3)
        size = 1 + (1 - hit) ** 2 * 0.9 - math.sin(hit * math.pi) * 0.08
        p.save()
        p.translate(art.center())
        p.scale(size, size)
        p.translate(-art.center())
        shape = QPainterPath()
        shape.addPolygon(slanted(art, 16))
        shape.closeSubpath()
        p.fillPath(shape, color)
        if style in RAYS:
            p.setClipPath(shape)
            self._paint_rays(p, art.center(), QColor(255, 255, 255, 80), age, 90)
        if age < 0.4:  # вспышка в момент удара
            p.fillPath(shape, QColor(255, 255, 255, int(255 * (1 - age / 0.4))))
        p.setClipping(False)
        icon(p, QRectF(art.center().x() - 35, art.center().y() - 31, 62, 62), card.get("icon", "death-skull"), INK)
        p.restore()

    @staticmethod
    def _paint_rays(p: QPainter, center: QPointF, color: QColor, age: float, radius: float) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        for i in range(12):
            a, b = i * math.tau / 12 + age * 0.5, i * math.tau / 12 + age * 0.5 + 0.24
            p.drawPolygon(QPolygonF([center, center + QPointF(math.cos(a), math.sin(a)) * radius,
                                     center + QPointF(math.cos(b), math.sin(b)) * radius]))

    @staticmethod
    def _paint_shine(p: QPainter, rect: QRectF, color: QColor, t: float) -> None:
        x = rect.left() + (rect.width() + 160) * t - 80
        shine = QLinearGradient(x - 60, rect.top(), x + 60, rect.top() + 34)
        clear, light = QColor(color), QColor(color)
        clear.setAlpha(0)
        light.setAlpha(130)
        shine.setColorAt(0, clear)
        shine.setColorAt(0.5, light)
        shine.setColorAt(1, clear)
        p.fillRect(rect, QBrush(shine))

    @staticmethod
    def _paint_shards(p: QPainter, center: QPointF, card: dict, shards: list, age: float) -> None:
        t = age - 0.12
        if not 0 < t < 1.1:
            return
        p.setPen(Qt.PenStyle.NoPen)
        color = QColor(STYLES.get(card["style"], ("#ffffff", ""))[0])
        for i, (angle, speed, size, turn) in enumerate(shards):
            shade = QColor("#fff3d6") if i % 4 == 0 else QColor(color)
            shade.setAlphaF(max(0.0, 1 - t / 1.1))
            distance = speed * (1 - math.exp(-3 * t)) / 1.6
            p.save()
            p.translate(center.x() + math.cos(angle) * distance, center.y() + math.sin(angle) * distance * 0.7 + 70 * t * t)
            p.rotate(math.degrees(angle + turn * t))
            p.setBrush(shade)
            p.drawPolygon(QPolygonF([QPointF(-size, -size / 3), QPointF(size, 0), QPointF(-size / 2, size / 2)]))
            p.restore()
