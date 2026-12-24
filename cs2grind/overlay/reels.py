"""Колесо, апгрейд и аукцион поверх игры.

Окна маленькие и без браузера: Windows смешивает с игрой только их площадь, а не весь экран.
Всё тяжёлое (сектора, надписи, ободок, тени) рисуется один раз в картинку. В кадре остаются
поворот готового диска и стрелка.
"""
from __future__ import annotations

import copy
import math
import random
import time
from collections import deque
from typing import Callable

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient

from ..config import DEFAULTS
from ..motion import travelled
from .theme import MovableWindow, advance, font, icon, ink_on, number, shape_path

RARITY = ("#5b7bff", "#ffb224", "#b05cff", "#3fc48a", "#f4484f", "#33b8d6", "#e044d6", "#ff8a3c", "#9db13a")
NEON = ("#00e5ff", "#ff3df2", "#b6ff3d", "#ffd23d", "#8d6bff", "#ff5b4d")
THEME = ("#ffb224", "#3a4150", "#9aa2b0", "#59616f")
DARK, LIGHT, MUTED, BAD = "#0c0e13", "#f6f4ee", "#c9cdd6", "#ff5a52"
PEGS, TICKS = 36, 72
FACE = "narrow"
CENTER = Qt.AlignmentFlag.AlignCenter


def lot_color(sector: dict, skin: str) -> str:
    table = {"neon": NEON, "theme": THEME}.get(skin, RARITY)
    return sector.get("color") or table[sector["id"] % len(table)]


def zone_color(chance: float) -> str:
    return "#4fd486" if chance >= 0.4 else "#ffc13d" if chance >= 0.15 else "#ff8a3c" if chance >= 0.05 else "#ff4d4d"


def tone(color: str, alpha: float) -> QColor:
    out = QColor(color)
    out.setAlphaF(max(0.0, min(1.0, alpha)))
    return out


def layer(size: float, ratio: float) -> tuple[QPixmap, QPainter]:
    """Прозрачная картинка с началом координат в центре."""
    pixmap = QPixmap(math.ceil(size * ratio), math.ceil(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    p.translate(size / 2, size / 2)
    p.setPen(Qt.PenStyle.NoPen)
    return pixmap, p


def spot(p: QPainter, radius: float, alpha: float = 0.62) -> None:
    """Мягкое тёмное пятно, чтобы картинка читалась на светлой карте."""
    shade = QRadialGradient(0, 0, radius)
    shade.setColorAt(0.8, tone("#06080c", alpha))
    shade.setColorAt(1, tone("#06080c", 0))
    p.setBrush(shade)
    p.drawEllipse(QPointF(0, 0), radius, radius)


def fit(value: str, size: float, room: float, low: float = 0.55) -> tuple[str, float]:
    """Длинную надпись сначала мельчим, потом обрезаем."""
    wide = advance(FACE, size, value)
    if wide > room:
        size = max(size * low, size * room / wide)
    while len(value) > 2 and advance(FACE, size, value) > room:
        value = value.rstrip("…")[:-1].rstrip() + "…"
    return value, size


def pie(radius: float, start: float, share: float) -> QPainterPath:
    """Сектор: доли оборота по часовой стрелке от верха."""
    path, box = QPainterPath(), QRectF(-radius, -radius, 2 * radius, 2 * radius)
    if share >= 0.9999:
        path.addEllipse(box)
        return path
    path.moveTo(0, 0)
    path.arcTo(box, 90 - start * 360, -share * 360)
    path.closeSubpath()
    return path


def make_disc(sectors: list[dict], skin: str, size: float, ratio: float) -> QPixmap:
    pixmap, p = layer(size, ratio)
    unit, neon, start = size / 1000, skin == "neon", 0.0
    radius = 440 * unit
    shade = QRadialGradient(0, 0, radius)
    for at, color in ((0, tone("#000000", 0.5)), (0.55, tone("#000000", 0.08)), (1, tone("#ffffff", 0.07))):
        shade.setColorAt(at, color)
    for sector in sectors:
        color = lot_color(sector, skin)
        shape = pie(radius, start, sector["share"])
        p.fillPath(shape, QColor("#12151b" if neon else color))
        p.fillPath(shape, shade)
        if neon:
            p.setPen(QPen(QColor(color), 34 * unit, cap=Qt.PenCapStyle.FlatCap))
            r = radius - 17 * unit
            p.drawArc(QRectF(-r, -r, 2 * r, 2 * r), round((90 - start * 360) * 16), round(-sector["share"] * 5760))
        if len(sectors) > 1:
            p.setPen(QPen(QColor("#12151b"), (2 if len(sectors) > 60 else 5) * unit))
            angle = start * math.tau - math.pi / 2
            p.drawLine(QPointF(0, 0), QPointF(math.cos(angle) * radius, math.sin(angle) * radius))
        room = sector["share"] * math.tau * 440 * 0.72
        if room >= 13:
            text, height = fit(sector["name"], min(54, room * 0.62) * unit, 310 * unit)
            p.save()
            p.rotate((start + sector["share"] / 2) * 360 - 90)
            p.setFont(font(FACE, height))
            p.setPen(QColor(color) if neon else ink_on(QColor(color)))
            p.drawText(QRectF(0, -height, radius - 34 * unit, 2 * height), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, text)
            p.restore()
        start += sector["share"]
    # Ободок со штырьками крутится вместе с диском, поэтому тоже в картинке.
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(DARK), 30 * unit))
    p.drawEllipse(QPointF(0, 0), 455 * unit, 455 * unit)
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(PEGS):
        angle, big = i / PEGS * math.tau - math.pi / 2, i % 3 == 0
        p.setBrush(QColor("#ffb224" if big else "#8b93a1"))
        dot = (8 if big else 5) * unit
        p.drawEllipse(QPointF(math.cos(angle) * 455 * unit, math.sin(angle) * 455 * unit), dot, dot)
    p.end()
    return pixmap


def make_hub(size: float, ratio: float) -> QPixmap:
    pixmap, p = layer(size, ratio)
    unit = size / 1000
    p.setPen(QPen(QColor("#ffb224"), 4 * unit))
    p.drawEllipse(QPointF(0, 0), 471 * unit, 471 * unit)
    shade = QRadialGradient(-14 * unit, -18 * unit, 90 * unit)
    shade.setColorAt(0, QColor("#3b414d"))
    shade.setColorAt(1, QColor("#11141a"))
    p.setBrush(shade)
    p.setPen(QPen(QColor("#ffb224"), 5 * unit))
    p.drawEllipse(QPointF(0, 0), 70 * unit, 70 * unit)
    for _ in range(4):  # перекрестие прицела
        p.fillRect(QRectF(-3.5 * unit, -40 * unit, 7 * unit, 25 * unit), QColor("#ffb224"))
        p.rotate(90)
    p.end()
    return pixmap


SLIDE = 0.22  # за сколько секунд маленькое окно выезжает справа и уезжает


class Reel(MovableWindow):
    """Окно с анимацией: таймер идёт, только пока есть что показывать."""

    big = False  # меню открыто: крупно по центру
    slides = False

    def __init__(self, play: Callable[[str], None], moved: Callable[[float, float], None] = lambda x, y: None):
        super().__init__(moved)
        self.play_sound = play
        self.seen: Callable[[], None] = lambda: None  # окно появилось, исчезло или сменило размер
        self._born = 0.0
        self.allowed = False  # игра на экране
        self.stage = {"smooth": True, "confetti": True, "light": False}
        self.spin: dict | None = None
        self.done: Callable[[], None] = lambda: None
        self._queue: deque[dict] = deque()
        self._bits: list[list] = []
        self._bits_at = 0.0
        self._landed = False
        self._mark, self._ticked = None, 0.0
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._frame)

    # Наследники задают: _prepare, _linger, _mark_at, _finish, _paint.
    def push(self, spin: dict) -> None:
        if time.time() > spin["started"] + spin["seconds"] + 1:
            return
        if self.spin and self._landed and self.spin.get("mode") != "bonus":
            self._start(spin)  # прошлый итог уже видели
        elif self.spin:
            self._queue.append(spin)
        else:
            self._start(spin)

    def _start(self, spin: dict) -> None:
        self.spin, self._landed, self._mark, self._bits = spin, False, None, []
        again = self.isVisible()
        self._prepare()
        self._sync()
        self.seen()
        if again and self.isVisible():
            self.play_sound("spin")

    def allow(self, allowed: bool) -> None:
        if allowed != self.allowed:
            self.allowed = allowed
            self._sync()

    def _sync(self) -> None:
        # Прокрут, который ждёт очереди за апгрейдом, показываем только к его началу.
        due = bool(self.spin) and time.time() >= self.spin["started"] - 0.8
        shown = due and self.allowed
        if shown and not self.isVisible():
            self._born = time.time() if time.time() < self.spin["started"] + 0.3 else self._born
            self.show()
            self.raise_()
            if not self._landed:
                self.play_sound("spin")
            self.seen()
        elif not shown and self.isVisible():
            self.hide()
            self.seen()
        if self.spin:  # спрятанное окно не рисуется, но серия доигрывается
            self._timer.start((16 if self.stage["smooth"] and not self.stage["light"] else 33) if shown else 200)
        else:
            self._timer.stop()

    def enlarge(self, big: bool) -> None:
        if big != self.big:
            self.big = big
            if self.spin:
                self._prepare()
                self.update()
                self.seen()

    def _dock(self, cfg: dict) -> None:
        """Справа, над патронами и списком оружия: сам угол занят интерфейсом CS2."""
        area = self.area or self.screen().geometry()
        if self.big or cfg["place"] == "center":
            self.move(area.center().x() - self.width() // 2, max(area.top(), area.center().y() - self.height() // 2))
        elif cfg["place"] == "custom":
            self.put(cfg["x"], cfg["y"])
        elif self._drag_from is None:
            self.move(area.right() - self.width() - 24, max(area.top(), area.top() + round(area.height() * 0.72) - self.height()))

    def _over(self) -> float:
        return self.spin["started"] + self.spin["seconds"] + self._linger()

    def _slide(self) -> float:
        """Какая часть окна ещё за краем: 0 — стоит на месте."""
        if not self.slides or self.big or self.movable:
            return 0.0
        now = time.time()
        come, leave = 1 - (now - self._born) / SLIDE, 0.0 if self._queue else 1 - (self._over() - now) / SLIDE
        return min(1.0, max(0.0, come, leave)) ** 2

    def configure(self, stage: dict) -> None:
        if stage != self.stage:
            self.stage = stage
            self._sync()

    def reset(self) -> None:
        self.spin = None
        self._queue.clear()
        self._sync()

    def progress(self) -> float:
        return min(1.0, max(0.0, (time.time() - self.spin["started"]) / self.spin["seconds"]))

    def _frame(self) -> None:
        spin, now = self.spin, time.time()
        if not spin:
            return
        if self.allowed and not self.isVisible():
            self._sync()
        t = self.progress()
        if not self._landed:
            mark = self._mark_at(t)
            if mark != self._mark:
                if self._mark is not None and now - self._ticked > 0.045 and self.isVisible():
                    self._ticked = now
                    self.play_sound("tick")
                self._mark = mark
            if t >= 1:
                self._landed = True
                self._finish(self.isVisible())
                self.done()
        elif now > self._over():
            if self._queue:
                self._start(self._queue.popleft())
            elif self.movable:
                return  # окно двигают мышью: не прячем
            else:
                self.reset()
            return
        elif not self._bits and not self._slide():
            return  # картинка стоит: кадры не тратим
        self.update()

    # ---------- общее рисование ----------
    def _burst(self, x: float, y: float, colors: list[str], count: int) -> None:
        if not self.stage["confetti"] or self.stage["light"]:
            return
        power = self.height() * 0.9
        for _ in range(count):
            angle, speed = random.uniform(0, math.tau), power * random.uniform(0.15, 1)
            self._bits.append([x, y, math.cos(angle) * speed, math.sin(angle) * speed - power * 0.35,
                               QColor(random.choice(colors)), random.uniform(3, 7), random.uniform(0, 180)])
        self._bits_at = time.time()

    def _paint_bits(self, p: QPainter) -> None:
        age = time.time() - self._bits_at
        if age > 1.7:
            self._bits = []
            return
        p.setOpacity(min(1.0, (1.7 - age) / 0.5))
        slow = (1 - math.exp(-2.2 * age)) / 2.2
        for x, y, vx, vy, color, size, turn in self._bits:
            p.save()
            p.translate(x + vx * slow, y + vy * slow + self.height() * 0.42 * age * age)
            p.rotate(turn + age * 420)
            p.fillRect(QRectF(-size / 2, -size / 4, size, size / 2), color)
            p.restore()
        p.setOpacity(1)

    def paintEvent(self, _event) -> None:
        if not self.spin:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, not self.stage["light"])
        if away := self._slide():
            p.translate(self.width() * away, 0)
        self._paint(p)
        if self._bits:
            self._paint_bits(p)
        p.end()


SAMPLE = {
    "mode": "classic", "result": "win", "winner": "Моё место", "name": "Моё место", "index": 0, "roll": 0.1, "turns": 1.0,
    "seconds": 1, "started": 0.0, "ease": {"kind": "smooth"}, "goal": 2, "wins": 0, "left": 0,
    "sectors": [{"id": i, "name": name, "share": 0.25} for i, name in enumerate(("Моё место", "F7", "Перетащи", "Готово"))],
}


DIAL_SAMPLE = {"mode": "quick", "won": False, "chance": 0.5, "roll": 0.5, "stake": 100, "target": 200, "win": 0, "seconds": 1, "started": 0.0,
               "ease": {"kind": "smooth"}}


class WheelWindow(Reel):
    """Колесо аукциона и бесплатный прокрут."""

    dock: dict | None = None  # бесплатный прокрут стоит на месте апгрейда

    def __init__(self, play: Callable[[str], None], moved: Callable[[float, float], None] = lambda x, y: None):
        super().__init__(play, moved)
        self.fun = copy.deepcopy(DEFAULTS["fun"])
        self._flick, self._at = 0.0, 0.0

    def apply(self, fun: dict, movable: bool) -> None:
        """Настройки из меню. При перетаскивании по F7 вместо пустоты стоит образец."""
        changed, self.fun = fun != self.fun, fun
        self.setWindowOpacity(fun["opacity"])
        self.set_movable(movable)
        if movable and not self.spin:
            self.spin, self._landed, self._bits = SAMPLE, True, []
            changed = True
        elif not movable and self.spin is SAMPLE:
            self.reset()
        if self.spin and changed:
            self._prepare()
            self._sync()
            self.update()

    def _prepare(self) -> None:
        area, spin = self.area or self.screen().geometry(), self.spin
        bonus, shape = spin["mode"] == "bonus", self.fun["shape"]
        size = 44 if self.dock and self.big else self.dock["size"] if self.dock else None
        self._side = round(area.height() * (size * 0.9 if size else 0.78 * self.fun["size"]) / 100)
        self._pad = round(self._side * 0.05)
        self._bar = round(max(area.height() * 0.04, self._side * 0.17)) if self.fun["names"] else 0
        width = self._side + 2 * self._pad
        if shape == "strip":
            self._wide, self._tall = round(self._side * 2.2), round(self._side * 0.42)
        else:
            self._wide, self._tall = width, width if shape == "full" else width // 2 + round(self._side * 0.09)
        self.setFixedSize(self._wide, self._tall + self._bar)
        place = self.fun["place"]
        if self.dock:
            self._dock(self.dock)
        elif place == "custom":
            self.put(self.fun["x"], self.fun["y"])
        elif self._drag_from is None:
            gap = round(area.height() * 0.008)
            x = area.left() + 24 if place.endswith("left") else area.right() - self._wide - 24 if place.endswith("right") else area.center().x() - self._wide // 2
            y = area.top() + gap if place.startswith("top") else area.bottom() - self.height() - gap if place.startswith("bottom") else area.center().y() - self.height() // 2
            self.move(x, max(area.top(), y))
        ratio = self.devicePixelRatioF()
        self._disc = make_disc(spin["sectors"], "rarity" if bonus else self.fun["skin"], self._side, ratio)
        self._hub = make_hub(self._side, ratio)
        self._back, p = layer(width, ratio)
        if not self.stage["light"]:
            spot(p, width / 2)
        p.end()
        self._edges, total = [], 0.0
        for sector in spin["sectors"]:
            total += sector["share"]
            self._edges.append(total)
        self._note = {"classic": "Крутим", "knockout": "Кто вылетит", "bracket": spin.get("stage", ""), "bonus": f"{spin.get('label')}: бесплатный прокрут",
                      }.get(spin["mode"]) or f"До {spin.get('goal')} побед"

    def _linger(self) -> float:
        if self.dock:
            return 3
        return self.fun["linger"] + (2 if self.spin["winner"] and self.spin["mode"] != "bonus" else 0)

    def position(self, t: float) -> float:
        """Какая точка диска под стрелкой, в оборотах."""
        spin = self.spin
        return spin["roll"] + spin["turns"] - travelled(t, spin["turns"], spin["ease"])

    def _mark_at(self, t: float) -> int:
        mark = math.floor(self.position(t) * PEGS)
        self._flick = 1.0 if mark != self._mark else self._flick * (0.86 if self.stage["smooth"] else 0.74)
        return mark

    def _sector(self, position: float) -> dict:
        at = position % 1
        return next((s for s, edge in zip(self.spin["sectors"], self._edges) if at < edge), self.spin["sectors"][-1])

    def _finish(self, seen: bool) -> None:
        self._flick = 0
        if not seen:
            return
        spin = self.spin
        self.play_sound("land")
        good = spin["mode"] != "bonus" or spin["sectors"][spin["index"]]["id"] >= 3
        self.play_sound("lose" if spin["result"] == "out" else "jackpot" if spin["winner"] and good else "win")
        if spin["winner"]:
            for dx in (0.25, 0.75):
                self._burst(self.width() * dx, self._tall / 2, ["#ffcf3f", "#ffffff", "#5b7bff", "#f4484f"], 45)

    def _paint(self, p: QPainter) -> None:
        spin, side, middle, unit = self.spin, self._side, self.width() / 2, self._side / 1000
        position = spin["roll"] if self._landed else self.position(self.progress())
        if self.fun["shape"] == "strip":
            self._paint_strip(p, position)
            if self._bar:
                self._paint_bar(p, position)
            return
        p.save()
        if self.fun["shape"] == "half":
            p.setClipRect(QRectF(0, 0, self._wide, self._tall))
        p.drawPixmap(0, 0, self._back)
        p.save()
        p.translate(middle, middle)
        p.save()
        p.rotate(-(position % 1) * 360)
        p.drawPixmap(QPointF(-side / 2, -side / 2), self._disc)
        p.restore()
        if self._landed:  # всё, кроме выпавшего сектора, гаснет
            rest = 1 - spin["sectors"][spin["index"]]["share"]
            if rest > 0.0001:
                p.fillPath(pie(440 * unit, self._edges[spin["index"]] - position, rest), tone("#080a0e", 0.68))
        p.drawPixmap(QPointF(-side / 2, -side / 2), self._hub)
        p.translate(0, -492 * unit)
        p.rotate(self._flick * 24)
        p.setPen(QPen(QColor(DARK), 5 * unit))
        p.setBrush(QColor(LIGHT))
        p.drawPolygon(QPolygonF([QPointF(x * unit, y * unit) for x, y in ((-26, -6), (26, -6), (5, 76), (-5, 76))]))
        p.restore()
        p.restore()
        if self._bar:
            self._paint_bar(p, position)

    def _paint_strip(self, p: QPainter, position: float) -> None:
        """Лента вместо колеса: те же сектора едут мимо стрелки посередине."""
        wide, tall, skin = self._wide, self._tall, "rarity" if self.spin["mode"] == "bonus" else self.fun["skin"]
        sectors, turn = self.spin["sectors"], wide * min(5.0, max(1.6, 0.12 / min(s["share"] for s in self.spin["sectors"])))
        x = wide / 2 - (position % 1) * turn
        x -= math.ceil(x / turn) * turn
        p.fillRect(QRectF(0, 0, wide, tall), tone("#0a0c11", 0.93))
        index = 0
        while x < wide:
            sector = sectors[index % len(sectors)]
            width = sector["share"] * turn
            if x + width > 0:
                tile, color = QRectF(x + 2, tall * 0.08, width - 4, tall * 0.84), QColor(lot_color(sector, skin))
                hit = self._landed and tile.left() <= wide / 2 <= tile.right() + 4
                p.fillRect(tile, color)
                if self._landed and not hit:
                    p.fillRect(tile, tone("#080a0e", 0.68))
                if width > 26:
                    text, height = fit(sector["name"], tall * 0.34, width - 16, 0.6)
                    p.setFont(font(FACE, height))
                    p.setPen(ink_on(color))
                    p.drawText(tile, CENTER, text)
            x += width
            index += 1
        p.setPen(QPen(QColor(DARK), 2))
        p.setBrush(QColor(LIGHT))
        half = tall * 0.12
        for y, tip in ((0, tall * 0.2), (tall, tall * 0.8)):
            p.drawPolygon(QPolygonF([QPointF(wide / 2 - half, y), QPointF(wide / 2 + half, y), QPointF(wide / 2, tip)]))

    def _paint_bar(self, p: QPainter, position: float) -> None:
        spin, strip = self.spin, self.fun["shape"] == "strip"
        box = QRectF(0 if strip else self._pad, self._tall, self._wide if strip else self._side, self._bar)
        title, note, color, strike = self._sector(position)["name"], self._note, LIGHT, False
        if self._landed:
            title, color = spin["winner"] or spin["name"], "#ffb224" if spin["winner"] else LIGHT
            if spin["mode"] == "bonus":
                note = spin["label"]
            elif spin["winner"]:
                note = {"classic": "Выпало", "bracket": "Чемпион"}.get(spin["mode"], "Победитель")
            elif spin["result"] == "out":
                note, color, strike = f"Выбывает. Осталось {spin['left']}", BAD, True
            else:
                note = "Проходит дальше" if spin["result"] == "pass" else f"Побед: {spin['wins']} из {spin['goal']}"
        p.fillRect(box, tone("#0a0c11", 0.93))
        p.fillRect(QRectF(box.left(), box.bottom() - 4, box.width(), 4), QColor("#ffb224"))
        small, room = box.height() * 0.26, box.width() - 30
        note, small = fit(note, small, room, 0.75)
        p.setFont(font(FACE, small))
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(box.left(), box.top() + box.height() * 0.08, box.width(), box.height() * 0.28), CENTER, note)
        title, height = fit(title, box.height() * 0.5, room)
        face = font(FACE, height)
        p.setFont(face)
        p.setPen(QColor(color))
        line = QRectF(box.left(), box.top() + box.height() * 0.34, box.width(), box.height() * 0.58)
        p.drawText(line, CENTER, title)
        if strike:
            half = advance(FACE, height, title) / 2
            p.fillRect(QRectF(line.center().x() - half, line.center().y(), 2 * half, max(2, height * 0.06)), QColor(BAD))


class DialWindow(Reel):
    """Апгрейд по клавише."""

    slides = True

    def __init__(self, play: Callable[[str], None], moved: Callable[[float, float], None] = lambda x, y: None):
        super().__init__(play, moved)
        self.quick = dict(DEFAULTS["quick"])

    def apply(self, quick: dict, movable: bool) -> None:
        changed, self.quick = quick != self.quick, quick
        self.set_movable(movable)
        if movable and not self.spin:
            self.spin, self._landed, self._bits = DIAL_SAMPLE, True, []
            changed = True
        elif not movable and self.spin is DIAL_SAMPLE:
            self.reset()
        if self.spin and changed:
            self._prepare()
            self._sync()
            self.seen()
            self.update()

    def _prepare(self) -> None:
        area, spin = self.area or self.screen().geometry(), self.spin
        small = self._small = not self.big and self.quick["size"] < 34
        self._side = round(area.height() * (44 if self.big else self.quick["size"]) / 100)
        self._bar = round(max(area.height() * 0.034, self._side * 0.17))
        self.setFixedSize(self._side, self._side + self._bar)
        self._dock(self.quick)
        self._color = zone_color(spin["chance"])
        self._turns = 6 + spin["roll"] - spin["chance"] / 2
        self._face, p = layer(self._side, self.devicePixelRatioF())
        unit, half = self._side / 540, spin["chance"] / 2
        spot(p, self._side / 2, 0.62 if small else 0.84)
        for i in range(0, TICKS, 3 if small else 1):  # на маленьком круге частые деления слились бы
            inside = abs((i / TICKS + 0.5) % 1 - 0.5) <= half
            p.fillRect(QRectF((-4 if small else -2) * unit, -232 * unit, (8 if small else 4) * unit, (24 if i % 6 == 0 else 15) * unit), tone(self._color if inside else "#f4f3ee", 0.95 if inside else 0.25))
            p.rotate(360 / TICKS * (3 if small else 1))
        self._arc(p, 188, 26, 0, 1, tone("#f4f3ee", 0.12))
        for wide, alpha in ((58, 0.07), (46, 0.1), (36, 0.16)):  # свечение без размытия в каждом кадре
            self._arc(p, 188, wide, -half, spin["chance"], tone(self._color, alpha))
        self._arc(p, 188, 26, -half, spin["chance"], QColor(self._color))
        self._arc(p, 160, 2, 0, 1, tone("#f4f3ee", 0.3))
        p.end()

    def _arc(self, p: QPainter, radius: float, width: float, start: float, share: float, color: QColor) -> None:
        unit = self._side / 540
        p.setPen(QPen(color, width * unit, cap=Qt.PenCapStyle.FlatCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        r = radius * unit
        p.drawArc(QRectF(-r, -r, 2 * r, 2 * r), round((90 - start * 360) * 16), round(-share * 5760))
        p.setPen(Qt.PenStyle.NoPen)

    def _linger(self) -> float:
        return 2.6 if self.big else 2.0

    def position(self, t: float) -> float:
        return travelled(t, self._turns, self.spin["ease"])

    def _mark_at(self, t: float) -> int:
        return math.floor(self.position(t) * TICKS)

    def _finish(self, seen: bool) -> None:
        if not seen:
            return
        spin = self.spin
        self.play_sound("land")
        if not spin["won"]:
            self.play_sound("lose")
            return
        self.play_sound("jackpot" if spin["target"] / spin["stake"] >= 5 else "win")
        self._burst(self._side / 2, self._side / 2, [self._color, "#ffcf3f", "#ffffff"], 24 if self._small else 80)

    def _paint(self, p: QPainter) -> None:
        spin, side, unit, t = self.spin, self._side, self._side / 540, self.progress()
        angle, won = self.position(t), self._landed and spin["won"]
        lost = self._landed and not spin["won"]
        if lost:
            p.setOpacity(0.55)
        p.drawPixmap(0, 0, self._face)
        p.setOpacity(1)
        p.save()
        p.translate(side / 2, side / 2)
        trail = 0 if self._landed else min(0.3, (angle - self.position(t - 0.016 / spin["seconds"])) * 7)
        if trail > 0.02 and not self.stage["light"]:
            for i in range(6):
                self._arc(p, 188, 26, angle - trail * (i + 1) / 6, trail / 6, tone("#ffffff", 0.3 * (1 - i / 6)))
        p.save()
        p.rotate(angle * 360)
        p.setPen(QPen(QColor(DARK), 3 * unit))
        p.setBrush(QColor(BAD if lost else LIGHT))
        p.drawPolygon(QPolygonF([QPointF(x * unit, y * unit) for x, y in ((-13, -214), (13, -214), (4, -142), (-4, -142))]))
        p.restore()
        text = f"{spin['chance'] * 100:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"
        note, color = "шанс", LIGHT
        if won:
            text, note, color = f"+{number(spin['win'])}", "есть!", self._color
        elif lost:
            text, note, color = f"−{number(spin['stake'])}", "мимо", BAD
        text, height = fit(text, (140 if self._small else 100) * unit, 290 * unit)
        p.setFont(font(FACE, height))
        p.setPen(QColor(color))
        p.drawText(QRectF(-150 * unit, -80 * unit, 300 * unit, 120 * unit), CENTER, text)
        p.setFont(font(FACE, (46 if self._small else 30) * unit))
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(-150 * unit, (42 if self._small else 34) * unit, 300 * unit, (56 if self._small else 40) * unit), CENTER, note)
        p.restore()
        self._paint_bet(p)

    def _paint_bet(self, p: QPainter) -> None:
        spin, size = self.spin, self._bar * 0.62
        parts = [(number(spin["stake"]), LIGHT), ("→", "#8f96a3"), (number(spin["target"]), self._color)]
        gap, coin = size * 0.32, size * 0.9
        width = coin + sum(gap + advance(FACE, size, text) for text, _ in parts)
        if (room := self._side * 0.86) < width:  # большие суммы мельче, иначе не влезут
            size, gap, coin, width = (value * room / width for value in (size, gap, coin, width))
        x, y = (self._side - width) / 2, self._side
        p.fillPath(shape_path(QRectF(x - gap * 1.5, y, width + gap * 3, self._bar), "slanted", self._bar * 0.22), tone("#0a0c11", 0.93))
        icon(p, QRectF(x, y + (self._bar - coin) / 2, coin, coin), "two-coins", QColor("#ffb224"))
        x += coin
        p.setFont(font(FACE, size))
        for text, color in parts:
            x += gap
            p.setPen(QColor(color))
            wide = advance(FACE, size, text)
            p.drawText(QRectF(x, y, wide + 2, self._bar), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
            x += wide


class AuctionWindow(MovableWindow):
    """Таблица лотов с таймером. Перерисовывается раз в секунду, а не каждый кадр."""

    ROW, HEAD = 40, 58

    def __init__(self, moved: Callable[[float, float], None] = lambda x, y: None) -> None:
        super().__init__(moved)
        self.allowed = False
        self.under: QRect | None = None  # апгрейд или прокрут: нижние строки ему уступают
        self._view: dict | None = None
        self._text = ""
        self._timer = QTimer(self, interval=250)
        self._timer.timeout.connect(self._tick)

    def allow(self, allowed: bool) -> None:
        self.allowed = allowed
        self._sync()

    def give_way(self, under: QRect | None) -> None:
        if under != self.under:
            self.under = under
            self._sync()

    def show_view(self, view: dict | None) -> None:
        self._view = view
        self._sync()

    def _sync(self) -> None:
        shown = bool(self._view) and self.allowed
        if shown:
            cfg, lots = self._view["settings"], [lot for lot in self._view["lots"] if not lot["out"]]
            self._rows = sorted(lots, key=lambda lot: (-lot["sum"], lot["id"]))[:cfg["panel_lots"]]
            self._more = len(lots) - len(self._rows)
            area = self.area or self.screen().geometry()
            self._fit(area)
            if cfg["panel_place"] == "custom":
                self.put(cfg["panel_x"], cfg["panel_y"])
            elif self._drag_from is None:
                self.move(area.left() + 24 if cfg["panel_place"] == "left" else area.right() - self.width() - 24, area.top() + round(area.height() * 0.24))
            if self.under and not self.movable and self.y() + self.HEAD <= self.under.top() and self.geometry().intersects(self.under):
                rows = max(0, (self.under.top() - self.y() - self.HEAD - 28) // (self.ROW + 3))
                self._more, self._rows = self._more + len(self._rows[rows:]), self._rows[:rows]
                self._fit(area)
            self._timer.start()
            self._text = self._clock()
        else:
            self._timer.stop()
        if self.isVisible() != shown:
            self.setVisible(shown)
        self.update()

    def _fit(self, area: QRect) -> None:
        self.setFixedSize(min(330, round(area.width() * 0.26)), self.HEAD + len(self._rows) * (self.ROW + 3) + (28 if self._more else 0))

    def _left(self) -> float:
        timer = self._view["timer"]
        return max(0.0, timer["until"] - time.time()) if timer["running"] else timer["left"]

    def _clock(self) -> str:
        seconds = math.ceil(self._left())
        hours, rest = divmod(seconds, 3600)
        return (f"{hours}:" if hours else "") + f"{rest // 60:02}:{rest % 60:02}"

    def _tick(self) -> None:
        if (text := self._clock()) != self._text:
            self._text = text
            self.update(0, 0, self.width(), self.HEAD)

    def paintEvent(self, _event) -> None:
        if not self._view:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hurry = self._view["timer"]["running"] and self._left() < 30
        p.fillPath(shape_path(QRectF(0, 0, advance(FACE, 46, self._text) + 38, 52), "slanted", 12), QColor("#f4484f" if hurry else "#ffb224"))
        p.setFont(font(FACE, 46))
        p.setPen(QColor("#ffffff" if hurry else "#14110a"))
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        p.drawText(QRectF(14, 0, self.width(), 54), left, self._text)
        y, width = float(self.HEAD), self.width()
        for place, lot in enumerate(self._rows, 1):
            p.fillRect(QRectF(0, y, width, self.ROW), tone("#0e1117", 0.93))
            p.fillRect(QRectF(0, y, 5, self.ROW), QColor(lot_color(lot, self._view["settings"]["skin"])))
            amount = number(lot["sum"])
            wide = advance(FACE, 25, amount)
            p.setFont(font(FACE, 25))
            p.setPen(QColor("#9aa2b0"))
            p.drawText(QRectF(13, y, 24, self.ROW), left, str(place))
            p.setPen(QColor(LIGHT))
            p.drawText(QRectF(width - wide - 12, y, wide + 2, self.ROW), left, amount)
            name, size = fit(lot["name"], 24, width - wide - 66, 0.85)
            p.setFont(font(FACE, size))
            p.drawText(QRectF(40, y, width - wide - 60, self.ROW), left, name)
            y += self.ROW + 3
        if self._more:
            text = f"и ещё {self._more}"
            p.fillRect(QRectF(0, y, advance(FACE, 18, text) + 22, 25), tone("#0e1117", 0.85))
            p.setFont(font(FACE, 18))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(11, y, width, 25), left, text)
        p.end()
