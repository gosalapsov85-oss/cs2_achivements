"""Рисует карточку достижения или задания по оформлению."""
from __future__ import annotations

import math
import random

from PyQt6.QtCore import QPointF, QRectF, QSizeF, Qt
from PyQt6.QtGui import QBrush, QColor, QFontMetricsF, QLinearGradient, QPainter, QPen, QPolygonF

from .theme import STYLES, font, icon, ink_on, number, paint_pattern, shape_path

LEFT, RIGHT, CENTER = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignRight, Qt.AlignmentFlag.AlignHCenter
LEAVE = 0.3
SHARDS = {"epic": 18, "platinum": 14, "diamond": 22, "legendary": 34, "mythic": 60}
SHINE = {"silver", "gold", "platinum", "diamond", "rare", "epic", "legendary", "mythic"}
RAYS = {"diamond", "legendary", "mythic"}


def ease(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 1 - (1 - value) ** 3


def card_size(look: dict) -> QSizeF:
    s = look["size"] / 100
    height = {"plate": 92, "banner": 158, "compact": 54, "tile": 0}[look["layout"]] * s
    if look["layout"] == "tile":
        height = look["width"] * 0.62 + (30 + 18 * look["show_label"] + 20 * look["show_description"] + 28 * look["show_reward"]) * s
    return QSizeF(look["width"], height)


def make_shards(look: dict, style: str) -> list[tuple]:
    """Угол, скорость, размер, вращение."""
    count = round(SHARDS.get(style, 0) * look["shards"] / 100)
    return [(random.uniform(0, math.tau), random.uniform(120, 420), random.uniform(3, 9), random.uniform(-9, 9)) for _ in range(count)]


class CardPainter:
    def __init__(self, p: QPainter, look: dict, card: dict, age: float, seconds: float):
        self.p, self.look, self.card, self.age, self.seconds = p, look, card, age, seconds
        self.s, self.style = look["size"] / 100, card["style"]
        color, self.label = STYLES.get(self.style, (look["accent"], ""))
        self.label = card.get("label", self.label)
        self.color = QColor(look["accent"] if look["color_mode"] == "accent" else color)
        self.ink = ink_on(self.color)
        self.text, self.muted = QColor(look["text"]), QColor(look["muted"])
        self.loud = self.style == "mythic" and look["color_mode"] == "rarity"  # вся карточка в цвете
        if self.loud:
            self.text = self.muted = QColor("#ffffff")

    def paint(self, rect: QRectF, shards: list) -> None:
        p, look, age = self.p, self.look, self.age
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.save()
        p.setOpacity(1 - ease((age - self.seconds) / LEAVE))
        if self.style == "mythic" and look["shake"] and age < 0.45:
            force = (0.45 - age) * 22
            p.translate(math.sin(age * 90) * force, math.cos(age * 70) * force * 0.6)
        enter = look["enter"]
        if enter == "drop":
            t = min(1.0, age / 0.45)
            p.translate(0, -(1 - ease(t)) * 120 + math.sin(t * math.pi) * 7)
            p.setOpacity(p.opacity() * min(1.0, t * 3))
        elif enter == "zoom":
            t = ease(age / 0.35)
            p.translate(rect.center())
            p.scale(1.7 - 0.7 * t, 1.7 - 0.7 * t)
            p.translate(-rect.center())
            p.setOpacity(p.opacity() * t)
        elif enter == "fade":
            p.setOpacity(p.opacity() * ease(age / 0.4))
        art = getattr(self, f"_{look['layout']}")(rect)
        self._shards(art.center(), shards)
        p.restore()

    # ---------- четыре вида ----------
    def _plate(self, rect: QRectF) -> QRectF:
        s, look = self.s, self.look
        art = QRectF(rect.left(), rect.top(), 96 * s, rect.height())
        body = QRectF(rect.left() + 16 * s, rect.top(), rect.width() - 16 * s, rect.height())
        with_body = self._body(body, art.center(), from_center=False)
        if with_body:
            left, right = art.right() + 14 * s, rect.right() - 16 * s - (look["corner"] * 0.5)
            used = 0.0
            if look["show_reward"] and self.card.get("reward"):
                used = self._write(QRectF(left, rect.top() + 9 * s, right - left, 34 * s), self._reward(), 34 * s,
                                   self.text if self.loud else self.color, RIGHT) + 12 * s
            lines = [(self.label, 13.5 * s, 18 * s, self.text if self.loud else self.color, True)] if look["show_label"] and self.label else []
            lines.append((self.card["title"], 28 * s, 32 * s, self.text, False))
            if look["show_description"] and self.card["description"]:
                lines.append((self.card["description"], 14 * s, 18 * s, self.muted, True))
            y = rect.center().y() - sum(line[2] for line in lines) / 2
            for value, size, height, color, small in lines:
                room = right - left - (used if y < rect.top() + 46 * s else 0)
                self._write(QRectF(left, y, room, height), value, size, color, small=small)
                y += height
            self.p.restore()
        self._art(art, 62 * s)
        return art

    def _compact(self, rect: QRectF) -> QRectF:
        s, look = self.s, self.look
        art = QRectF(rect.left(), rect.top(), rect.height() * 1.05, rect.height())
        if self._body(rect, art.center(), from_center=False):
            left, right = art.right() + 12 * s, rect.right() - 14 * s - look["corner"] * 0.4
            line = QRectF(left, rect.top(), right - left, rect.height())
            if look["show_reward"] and self.card.get("reward"):
                line.setRight(right - self._write(line, self._reward(), 26 * s, self.text if self.loud else self.color, RIGHT) - 12 * s)
            note = self.card["description"] if look["show_description"] else self.label if look["show_label"] else ""
            if note:
                self._write(QRectF(left, rect.center().y() - 21 * s, line.width(), 24 * s), self.card["title"], 23 * s, self.text)
                self._write(QRectF(left, rect.center().y() + 3 * s, line.width(), 16 * s), note, 12.5 * s, self.muted, small=True)
            else:
                self._write(line, self.card["title"], 25 * s, self.text)
            self.p.restore()
        self._art(art, 36 * s)
        return art

    def _banner(self, rect: QRectF) -> QRectF:
        s, look = self.s, self.look
        body = rect.adjusted(0, 38 * s, 0, 0)
        art = QRectF(rect.center().x() - 40 * s, rect.top(), 80 * s, 80 * s)
        if self._body(body, body.center(), from_center=True):
            y, width = rect.top() + 82 * s, rect.width() - 40 * s
            if not look["show_label"] or not self.label:
                y += 6 * s
            self._write(QRectF(rect.left() + 20 * s, y, width, 32 * s), self.card["title"], 32 * s, self.text, CENTER)
            y += 33 * s
            if look["show_description"]:
                self._write(QRectF(rect.left() + 20 * s, y, width, 18 * s), self.card["description"], 14 * s, self.muted, CENTER, True)
            side = body.width() / 2 - 58 * s
            tone, middle = self.text if self.loud else self.color, body.top() + 23 * s
            if look["show_label"]:
                self._write(QRectF(body.left() + 16 * s, middle - 12 * s, side, 24 * s), self.label, 14 * s, tone, small=True)
            if look["show_reward"] and self.card.get("reward"):
                self._write(QRectF(body.right() - 16 * s - side, middle - 14 * s, side, 28 * s), self._reward(), 27 * s, tone, RIGHT)
            self.p.restore()
        self._art(art, 52 * s)
        return art

    def _tile(self, rect: QRectF) -> QRectF:
        s, look = self.s, self.look
        art = QRectF(rect.left(), rect.top(), rect.width(), rect.width() * 0.62)
        if self._body(rect, art.center(), from_center=True):
            y, x, width = art.bottom() + 6 * s, rect.left() + 12 * s, rect.width() - 24 * s
            tone = self.text if self.loud else self.color
            if look["show_label"] and self.label:
                self._write(QRectF(x, y, width, 18 * s), self.label, 13 * s, tone, small=True)
                y += 18 * s
            self._write(QRectF(x, y, width, 26 * s), self.card["title"], 25 * s, self.text)
            y += 26 * s
            if look["show_description"]:
                self._write(QRectF(x, y, width, 18 * s), self.card["description"], 12.5 * s, self.muted, small=True)
                y += 20 * s
            if look["show_reward"] and self.card.get("reward"):
                self._write(QRectF(x, y, width, 26 * s), self._reward(), 25 * s, tone)
            self.p.restore()
        self._art(art, art.height() * 0.68, tile=True)
        return art

    # ---------- детали ----------
    def _write(self, rect: QRectF, value: str, size: float, color: QColor, align=LEFT, small=False) -> float:
        f = font(self.look["font_small" if small else "font"], size, small)
        metrics = QFontMetricsF(f)
        value = metrics.elidedText(value, Qt.TextElideMode.ElideRight, rect.width() + 1)
        self.p.setFont(f)
        self.p.setPen(color)
        self.p.drawText(rect, int(align | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextDontClip), value)
        return metrics.horizontalAdvance(value)

    def _reward(self) -> str:
        part = ease((self.age - 0.3) / 0.7)
        return f"+{number(self.card['reward'] if part >= 1 else round(self.card['reward'] * part))}"

    def _body(self, rect: QRectF, light: QPointF, from_center: bool) -> bool:
        """Фон карточки. После True вызывающий пишет текст и делает p.restore()."""
        p, look = self.p, self.look
        opened = ease((self.age - 0.16) / 0.38) if look["enter"] == "unfold" else 1.0
        if opened <= 0:
            return False
        shown = QRectF(rect)
        shown.setWidth(rect.width() * opened)
        if from_center:
            shown.moveCenter(rect.center())
        half = look["border"] / 2
        path = shape_path(shown.adjusted(half, half, -half, -half), look["shape"], look["corner"])
        p.save()
        p.setClipPath(path, Qt.ClipOperation.IntersectClip)
        back = QColor(look["bg"])
        back.setAlphaF(look["bg_opacity"] / 100)
        p.fillRect(rect, back)
        if self.loud:
            p.fillRect(rect, QColor(130, 18, 26, 215))
            if look["rays"]:
                self._rays(light, QColor(255, 120, 90, 60), rect.width() * 1.2)
        paint_pattern(p, rect, look["pattern"], self.color)
        if look["shine"] and self.style in SHINE and 0.35 < self.age < 1.15:
            self._shine(rect, (self.age - 0.35) / 0.8)
        if look["border"]:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(self.color, look["border"]))
            p.drawPath(path)
        return True

    def _art(self, rect: QRectF, size: float, tile: bool = False) -> None:
        """Плашка с иконкой впечатывается с отскоком."""
        p, look, age = self.p, self.look, self.age
        p.save()
        if look["enter"] == "unfold":
            hit = min(1.0, age / 0.3)
            scale = 1 + (1 - hit) ** 2 * 0.9 - math.sin(hit * math.pi) * 0.08
            p.translate(rect.center())
            p.scale(scale, scale)
            p.translate(-rect.center())
        path = shape_path(rect, look["shape"], min(look["corner"], rect.height() / 2))
        if tile:
            fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            fill.setColorAt(0, QColor(look["bg"]))
            fill.setColorAt(1, self.color)
            p.fillPath(path, QBrush(fill))
        else:
            p.fillPath(path, self.color)
        if look["rays"] and self.style in RAYS:
            p.save()
            p.setClipPath(path, Qt.ClipOperation.IntersectClip)
            self._rays(rect.center(), QColor(255, 255, 255, 38 if tile else 80), rect.width())
            p.restore()
        if look["flash"] and age < 0.4:
            p.fillPath(path, QColor(255, 255, 255, int(255 * (1 - age / 0.4))))
        shift = size * 0.05 if look["shape"] == "slanted" and not tile else 0
        icon(p, QRectF(rect.center().x() - size / 2 - shift, rect.center().y() - size / 2, size, size),
             self.card.get("icon", "death-skull"), QColor("#ffffff") if tile else self.ink)
        p.restore()

    def _rays(self, center: QPointF, color: QColor, radius: float) -> None:
        self.p.setPen(Qt.PenStyle.NoPen)
        self.p.setBrush(color)
        for i in range(12):
            a, b = i * math.tau / 12 + self.age * 0.5, i * math.tau / 12 + self.age * 0.5 + 0.24
            self.p.drawPolygon(QPolygonF([center, center + QPointF(math.cos(a), math.sin(a)) * radius,
                                          center + QPointF(math.cos(b), math.sin(b)) * radius]))

    def _shine(self, rect: QRectF, t: float) -> None:
        x = rect.left() + (rect.width() + 160) * t - 80
        shine = QLinearGradient(x - 60, rect.top(), x + 60, rect.top() + 34)
        clear, light = QColor(self.color), QColor(self.color)
        clear.setAlpha(0)
        light.setAlpha(130)
        for at, tone in ((0, clear), (0.5, light), (1, clear)):
            shine.setColorAt(at, tone)
        self.p.fillRect(rect, QBrush(shine))

    def _shards(self, center: QPointF, shards: list) -> None:
        p, t = self.p, self.age - 0.12
        if not 0 < t < 1.1:
            return
        p.setPen(Qt.PenStyle.NoPen)
        for i, (angle, speed, size, turn) in enumerate(shards):
            shade = QColor("#fff3d6") if i % 4 == 0 else QColor(self.color)
            shade.setAlphaF(max(0.0, 1 - t / 1.1))
            distance = speed * (1 - math.exp(-3 * t)) / 1.6
            p.save()
            p.translate(center.x() + math.cos(angle) * distance, center.y() + math.sin(angle) * distance * 0.7 + 70 * t * t)
            p.rotate(math.degrees(angle + turn * t))
            p.setBrush(shade)
            p.drawPolygon(QPolygonF([QPointF(-size, -size / 3), QPointF(size, 0), QPointF(-size / 2, size / 2)]))
            p.restore()
