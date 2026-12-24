"""Рисует мини-панель по оформлению. Окно здесь не нужно: так же строятся образцы для меню."""
from __future__ import annotations

import time

from PyQt6.QtCore import QRectF, QSizeF, Qt
from PyQt6.QtGui import QBrush, QColor, QFontMetricsF, QLinearGradient, QPainter, QPen

from .theme import advance, font, icon, ink_on, number, paint_pattern, shape_path

LEFT, RIGHT, CENTER = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignRight, Qt.AlignmentFlag.AlignHCenter
STAT_ICONS = {
    "kd": "death-skull", "hs": "headshot", "streak": "burning-meteor", "earned": "coins", "wins": "laurels-trophy",
    "clock": "time-bomb",
}
LINE_TASK = 210
SIDE_NAMES = {"deathmatch": "DM", "workshop": "мастерская", "other": "режим"}


def ban_left(state: dict) -> int:
    ban = state.get("ban")
    return max(0, round(ban["until"] - time.time())) if ban else 0


def blocks(look: dict, state: dict) -> list[dict]:
    session, stats, out = state.get("session", {}), state.get("stats", {}), []
    kind = state.get("status", {}).get("rewards", "")
    own = state.get("sides", {}).get(kind, {}) if kind in SIDE_NAMES else session  # в DM свой счёт, матчи он не портит
    kills, deaths = own.get("kills", 0), own.get("deaths", 0)
    values = {
        "kd": (f"K/D {SIDE_NAMES[kind]}" if kind in SIDE_NAMES else "K/D", f"{kills} / {deaths}", f"{kills / max(deaths, 1):.2f}"),
        "hs": ("HS", f"{round(100 * own.get('headshots', 0) / kills) if kills else 0}%", ""),
        "streak": ("Стрик", str(own.get("streak", 0)), ""),
        "earned": ("За сессию", f"+{number(session.get('credits', 0))}", ""),
        "wins": ("Побед подряд", str(stats.get("win_streak", 0)), ""),
        "clock": ("", time.strftime("%H:%M"), ""),
    }
    for key in look["blocks"]:
        if key == "balance":
            out.append({"kind": "balance"})
        elif key == "mission":
            if m := state.get("mission"):
                out.append({
                    "kind": "task", "icon": "on-target", "title": m["title"], "count": f"{m['progress']} / {m['target']}",
                    "progress": m["progress"] / max(1, m["target"]), "note": f"Задание {m['scope_label']}, +{number(m['reward'])}",
                })
        elif key == "progress":
            if n := state.get("nearest"):
                out.append({"kind": "task", "icon": n["icon"], "title": n["title"], "progress": n["progress"], "note": "",
                            "count": f"{number(n['value'])} / {number(n['target'])}"})
        else:
            label, value, extra = values[key]
            out.append({"kind": "stat", "key": key, "icon": STAT_ICONS[key], "label": label, "value": value, "extra": extra,
                        "hot": key == "streak" and own.get("streak", 0) >= 5})
    if left := ban_left(state):
        out.append({"kind": "stat", "key": "ban", "icon": "time-bomb", "label": "Не считаем", "value": f"{left // 60}:{left % 60:02}",
                    "extra": "накрутка", "hot": True})
    elif state.get("worn"):
        out.append({"kind": "stat", "key": "ban", "icon": "time-bomb", "label": "Не считаем:", "value": "перезайди на карту", "extra": "", "hot": True})
    elif kind == "farm":
        out.append({"kind": "stat", "key": "ban", "icon": "time-bomb", "label": "Карта для накрутки:", "value": "не считаем", "extra": "", "hot": True})
    return out


class HudPainter:
    def __init__(self, look: dict, state: dict):
        self.look, self.state = look, state
        self.s = look["size"] / 100
        self.items = blocks(look, state)
        self.lcd = look["layout"] == "lcd"
        self.accent = QColor(look["accent"])
        self.ink = ink_on(self.accent)
        self.text, self.muted = QColor(look["text"]), QColor(look["muted"])
        self.good, self.bad = QColor(look["good"]), QColor(look["bad"])
        self.main = self.accent  # цвет баланса и полос прогресса
        if self.lcd:  # тёмные символы на светящемся экране
            self.text, self.main = QColor(self.ink), QColor(self.ink)
            self.muted = QColor(self.ink)
            self.muted.setAlpha(185)
        self.mirror = look["align"] == "right"
        self.balance, self.credit = 0, None  # credit: (сколько, за что, доля времени 0..1)
        self._place()

    # ---------- раскладка ----------
    def _heights(self) -> dict:
        s = self.s
        return {"balance": 46 * s * max(0.75, self.look["number_size"] / 100), "stat": 34 * s, "task": 46 * s, "noted": 60 * s}

    def _stat_width(self, item: dict) -> float:
        look, s, width = self.look, self.s, 0.0
        if look["icons"]:
            width += 24 * s
        if look["labels"] and item["label"]:
            width += advance(look["font_small"], 14 * s, self._case(item["label"]), True) + 7 * s
        width += advance(look["font"], 22 * s, item["value"])
        if item["extra"]:
            width += advance(look["font_small"], 14 * s, item["extra"], True) + 7 * s
        return width

    def _rows(self, width: float) -> list[tuple[list[dict], float]]:
        """Показатели встают в строку, пока помещаются."""
        heights, rows, inner = self._heights(), [], width - 2 * self.look["pad"]
        used = 0.0
        for item in self.items:
            if item["kind"] == "stat":
                need = self._stat_width(item)
                if rows and rows[-1][0][0]["kind"] == "stat" and used + need + 18 * self.s <= inner:
                    rows[-1][0].append(item)
                    used += need + 18 * self.s
                    continue
                used = need
                rows.append(([item], heights["stat"]))
            else:
                rows.append(([item], heights["noted" if item.get("note") else item["kind"]]))
        return rows

    def _balance_width(self) -> float:
        text = number(self.state.get("balance", 0))
        size = 37 * self.s * self.look["number_size"] / 100
        return 28 * self.s + 9 * self.s + advance(self.look["font"], size, text) + 2 * self.look["pad"]

    def _place(self) -> None:
        look = self.look
        layout, gap, pad, width = look["layout"], look["gap"], look["pad"], float(look["width"])
        self.places: list[tuple[list[dict], QRectF]] = []
        self.panel: QRectF | None = None
        if not self.items:
            self.size = QSizeF(1, 1)
            return
        if layout == "line":
            x, height = 0.0, 46 * self.s
            for item in self.items:
                if item["kind"] == "balance":
                    w = max(self._balance_width(), 120 * self.s)
                elif item["kind"] == "stat":
                    w = self._stat_width(item) + 2 * pad
                else:
                    w = LINE_TASK * self.s + 2 * pad
                self.places.append(([item], QRectF(x, 0, w, height)))
                x += w + gap
            self.size = QSizeF(x - gap, height)
        elif layout == "ring":
            has_balance = any(i["kind"] == "balance" for i in self.items)
            dial = 118 * self.s if has_balance else 0.0
            rest = [i for i in self.items if i["kind"] != "balance"]
            self.items = rest
            left = dial + (8 * self.s if dial else 0)
            rows = self._rows(max(120.0, width - left)) if rest else []
            total = sum(h for _, h in rows) + gap * max(0, len(rows) - 1)
            height, y = max(dial, total), (max(dial, total) - total) / 2
            for row, h in rows:
                self.places.append((row, QRectF(left, y, max(120.0, width - left), h)))
                y += h + gap
            self.dial = QRectF(0, (height - dial) / 2, dial, dial) if dial else None
            self.size = QSizeF(max(120.0, width - left) + left if rows else dial, height)
        else:
            frame = {"card": 6 * self.s, "lcd": 12 * self.s}.get(layout, 0.0)
            y = frame
            for row, h in self._rows(width - 2 * frame):
                self.places.append((row, QRectF(frame, y, width - 2 * frame, h)))
                y += h + gap
            self.size = QSizeF(width, y - gap + frame)
            if frame:
                self.panel = QRectF(0, 0, width, self.size.height())

    # ---------- рисование ----------
    def paint(self, p: QPainter, balance: float, credit: tuple | None = None, movable: bool = False) -> None:
        look, layout = self.look, self.look["layout"]
        self.balance = balance if balance == self.state.get("balance") else round(balance)  # дробь видна, когда счёт добежал
        self.credit, self.p = credit, p
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.panel:
            if self.lcd:
                self._fill(self.panel, True)
                screen = self.panel.adjusted(7 * self.s, 7 * self.s, -7 * self.s, -7 * self.s)
                path = shape_path(screen, "round", 3)
                p.fillPath(path, self.accent)
                p.save()
                p.setClipPath(path)
                paint_pattern(p, screen, look["pattern"], QColor(0, 0, 0))
                p.restore()
            else:
                self._fill(self.panel, True)
        if layout == "ring" and self.dial:
            self._dial(self.dial)
        for row, rect in self.places:
            kind = row[0]["kind"]
            if not self.panel and layout != "clean" and not (kind == "balance" and layout == "plates"):
                self._fill(rect, True)
            if kind == "balance":
                self._balance(rect)
            elif kind == "stat":
                self._stats(row, rect)
            else:
                self._task(row[0], rect)
        if movable:  # видно, что панель можно взять мышью
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(look["accent"]), 2, Qt.PenStyle.DashLine))
            p.drawRect(QRectF(1, 1, self.size.width() - 2, max(2.0, self.size.height() - 2)))

    def _case(self, value: str) -> str:
        return value.upper() if self.look["upper"] else value

    def _flip(self, rect: QRectF) -> QRectF:
        return QRectF(self.size.width() - rect.right(), rect.top(), rect.width(), rect.height()) if self.mirror else rect

    def _label(self, rect: QRectF, value: str, size: float, color: QColor, align=LEFT, small=False) -> float:
        """Рисует строку, при зеркальной панели — отражённо. Возвращает ширину."""
        p, look = self.p, self.look
        f = font(look["font_small" if small else "font"], size, small)
        metrics = QFontMetricsF(f)
        value = metrics.elidedText(self._case(value), Qt.TextElideMode.ElideRight, rect.width() + 1)
        if self.mirror:
            align = {LEFT: RIGHT, RIGHT: LEFT}.get(align, align)
        flags = int(align | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextDontClip)
        rect = self._flip(rect)
        p.setFont(f)
        if look["shadow"] and not self.lcd:
            p.setPen(QColor(0, 0, 0, 190))
            p.drawText(rect.translated(look["shadow"], look["shadow"]), flags, value)
        p.setPen(color)
        p.drawText(rect, flags, value)
        return metrics.horizontalAdvance(value)

    def _icon(self, rect: QRectF, name: str, color: QColor) -> None:
        if self.look["shadow"] and not self.lcd:
            self.p.setOpacity(0.7)
            icon(self.p, self._flip(rect).translated(self.look["shadow"], self.look["shadow"]), name, QColor(0, 0, 0))
            self.p.setOpacity(1)
        icon(self.p, self._flip(rect), name, color)

    def _fill(self, rect: QRectF, decorated: bool = False, color: QColor | None = None) -> None:
        p, look = self.p, self.look
        rect = self._flip(rect)
        half = look["border"] / 2
        path = shape_path(rect.adjusted(half, half, -half, -half), look["shape"], look["corner"], self.mirror)
        if color:
            p.fillPath(path, color)
        else:
            fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            for at, key in ((0, "bg"), (1, "bg2")):
                tone = QColor(look[key])
                tone.setAlphaF(look["bg_opacity"] / 100)
                fill.setColorAt(at, tone)
            p.fillPath(path, QBrush(fill))
        if decorated:
            p.save()
            p.setClipPath(path)
            if not self.lcd:
                paint_pattern(p, rect, look["pattern"], self.accent)
            if look["stripe"]:
                strip = QRectF(rect.right() - look["stripe"] if self.mirror else rect.left(), rect.top(), look["stripe"], rect.height())
                p.fillRect(strip, self.accent)
            p.restore()
        if look["border"]:
            p.setPen(QPen(QColor(look["border_color"]), look["border"]))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

    def _inner(self, rect: QRectF) -> QRectF:
        extra = self.look["stripe"] if not self.panel and self.look["layout"] != "clean" else 0
        if self.panel and self.look["stripe"]:
            extra = max(0.0, self.look["stripe"] - 4)
        return rect.adjusted(self.look["pad"] + extra, 0, -self.look["pad"], 0)

    # ---------- баланс ----------
    def _swap(self) -> tuple[float, str, QColor] | None:
        """Начисление, показанное вместо баланса: насколько видно, текст, цвет."""
        if not self.credit:
            return None
        mode = self.look["credit"]
        if mode == "swap" or (mode == "slide" and self.look["layout"] in ("line", "ring")):
            amount, _, t = self.credit
            shown = max(0.0, min(1.0, t * 9, (1 - t) * 9))
            return shown, f"{'+' if amount > 0 else '−'}{number(abs(amount))}", self.good if amount > 0 else self.bad
        return None

    def _balance(self, rect: QRectF) -> None:
        look, s, p = self.look, self.s, self.p
        inner, layout = self._inner(rect), look["layout"]
        size = 37 * s * look["number_size"] / 100
        value, colored = number(self.balance), look["plate"] and layout in ("plates", "line", "card")
        coin = 26 * s * max(0.75, look["number_size"] / 100)
        used = coin + 9 * s + advance(look["font"], size, value)
        plate = QRectF(rect)
        if layout in ("plates", "card") and (colored or layout == "plates"):
            plate.setWidth(min(rect.width(), inner.left() - rect.left() + used + look["pad"] + (look["corner"] * 0.6 if look["shape"] == "slanted" else 0)))
        swap = self._swap()
        if not swap and self.credit:
            self._credit(rect, plate, inner.left() + used)
        if layout == "plates":
            self._fill(plate, not colored, self.accent if colored else None)
        elif colored:
            self._fill(plate, False, self.accent)
        color = self.ink if colored else self.main
        line = QRectF(inner.left() + coin + 9 * s, rect.top(), max(30.0, inner.width() - coin - 9 * s), rect.height())
        self._icon(QRectF(inner.left(), rect.center().y() - coin / 2, coin, coin), "two-coins", color)
        if swap:
            shown, text, tone = swap
            p.setOpacity(1 - shown)
            self._label(line, value, size, color)
            p.setOpacity(shown)
            self._label(line, text, size, self.ink if colored else tone)
            p.setOpacity(1)
        else:
            self._label(line, value, size, color)
        if look["flash"] and self.credit and self.credit[2] < 0.25:
            p.save()
            p.setOpacity(1 - self.credit[2] / 0.25)
            self._fill(plate, False, QColor(255, 255, 255, 190))
            p.restore()

    def _credit(self, rect: QRectF, plate: QRectF, after: float) -> None:
        amount, reason, t = self.credit
        look, s, p, mode = self.look, self.s, self.p, self.look["credit"]
        if mode == "none":
            return
        shown = 1 - (1 - max(0.0, min(1.0, t * 9, (1 - t) * 7))) ** 2
        separate = look["layout"] == "plates"
        left = plate.right() if separate else after + 12 * s
        area = QRectF(left, rect.top(), rect.right() - left, rect.height())
        if area.width() < 40:
            return
        p.save()
        if mode == "slide":
            back = area.adjusted(-look["corner"] - 4, 0, 0, 0) if separate else area
            p.setClipRect(self._flip(back))
            p.translate((1 - shown) * back.width() * (1 if self.mirror else -1), 0)
            if separate:
                self._fill(back)
        else:
            p.setOpacity(shown)
            p.translate(0, (0.5 - t) * 16 * s)
        inner = area.adjusted(8 * s, 0, -look["pad"], 0)
        tone, sign = (self.good, "+") if amount > 0 else (self.bad, "−")
        middle = rect.center().y()
        self._label(QRectF(inner.left(), middle - 21 * s, inner.width(), 25 * s), f"{sign}{number(abs(amount))}", 25 * s, tone)
        self._label(QRectF(inner.left(), middle + 3 * s, inner.width(), 16 * s), reason, 12.5 * s, self.text, small=True)
        p.restore()

    def _dial(self, rect: QRectF) -> None:
        look, s, p = self.look, self.s, self.p
        task = self.state.get("nearest") or {}
        circle = self._flip(rect)
        width = max(4.0, look["bar"] * 1.3)
        p.setPen(Qt.PenStyle.NoPen)
        tone = QColor(look["bg"])
        tone.setAlphaF(look["bg_opacity"] / 100)
        p.setBrush(tone)
        p.drawEllipse(circle)
        arc = circle.adjusted(width, width, -width, -width)
        track = QColor(self.accent)
        track.setAlpha(55)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(track, width, cap=Qt.PenCapStyle.FlatCap))
        p.drawArc(arc, -130 * 16, -280 * 16)
        p.setPen(QPen(self.accent, width, cap=Qt.PenCapStyle.FlatCap))
        p.drawArc(arc, -130 * 16, -round(280 * 16 * task.get("progress", 0)))
        value, color = number(self.balance), self.text
        if self.balance >= 100_000:
            value = f"{self.balance / 1000:.0f}K" if self.balance < 1_000_000 else f"{self.balance / 1_000_000:.1f}M"
        if swap := self._swap():
            shown, text, tone = swap
            if shown > 0.5:
                value, color = text, tone
        size, room = 31 * s * look["number_size"] / 100, rect.width() - 4 * width
        size *= min(1.0, room / max(1.0, advance(look["font"], size, value)))
        self._label(QRectF(rect.left(), rect.center().y() - 20 * s, rect.width(), 40 * s), value, size, color, CENTER)
        self._icon(QRectF(rect.center().x() - 11 * s, rect.top() + 21 * s, 22 * s, 22 * s), "two-coins", self.accent)
        if look["flash"] and self.credit and self.credit[2] < 0.25:
            p.setPen(QPen(QColor(255, 255, 255, round(230 * (1 - self.credit[2] / 0.25))), width))
            p.drawEllipse(arc)

    # ---------- показатели и задачи ----------
    def _stats(self, row: list[dict], rect: QRectF) -> None:
        look, s, inner = self.look, self.s, self._inner(rect)
        x = inner.left()
        for item in row:
            if look["icons"]:
                self._icon(QRectF(x, rect.center().y() - 9 * s, 18 * s, 18 * s), item["icon"], self.muted)
                x += 24 * s
            space = QRectF(x, rect.top(), max(10.0, inner.right() - x), rect.height())
            if look["labels"] and item["label"]:
                used = self._label(space, item["label"], 14 * s, self.muted, small=True) + 7 * s
                space.setLeft(space.left() + used)
            space.setLeft(space.left() + self._label(space, item["value"], 22 * s, self.main if item["hot"] else self.text))
            if item["extra"]:
                space.setLeft(space.left() + 7 * s)
                space.setLeft(space.left() + self._label(space, item["extra"], 14 * s, self.muted, small=True))
            x = space.left() + 18 * s

    def _task(self, item: dict, rect: QRectF) -> None:
        look, s, inner = self.look, self.s, self._inner(rect)
        art = min(30 * s, rect.height() - 12)
        self._icon(QRectF(inner.left(), rect.center().y() - art / 2, art, art), item["icon"], self.main if item["note"] else self.muted)
        left = inner.left() + art + 10 * s
        area = QRectF(left, rect.top(), inner.right() - left, rect.height())
        noted = item["note"] and look["layout"] != "line"
        bar, title = look["bar"], 20 * s
        block = title + 5 * s + bar + (17 * s if noted else 0)
        y = rect.center().y() - block / 2
        if noted:
            self._label(QRectF(area.left(), y - 1, area.width(), 16 * s), item["note"], 13 * s, self.main, small=True)
            y += 17 * s
        used = self._label(QRectF(area.left(), y, area.width(), title), item["count"], 14 * s, self.muted, RIGHT, True)
        self._label(QRectF(area.left(), y, area.width() - used - 10 * s, title), item["title"], 19 * s, self.text)
        track = QRectF(area.left(), y + title + 5 * s, area.width(), bar)
        tone = QColor(self.main if not self.lcd else self.ink)
        tone.setAlpha(60)
        shape, corner = ("slanted", bar / 2) if look["shape"] == "slanted" else ("round" if look["shape"] == "round" else "square", bar / 2)
        self.p.fillPath(shape_path(self._flip(track), shape, corner, self.mirror), tone)
        if item["progress"] > 0:
            track.setWidth(max(bar, track.width() * min(1.0, item["progress"])))
            self.p.fillPath(shape_path(self._flip(track), shape, corner, self.mirror), self.main)
