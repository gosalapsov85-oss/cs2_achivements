"""Блоки «Мастерской экрана». Один и тот же код рисует их поверх игры, в редакторе и для OBS.

Каждый блок — своё маленькое окно: перерисовывается только он и только когда изменился.
Размеры заданы для экрана высотой 1080 и растут вместе с ним.
"""
from __future__ import annotations

import math
import time

from PyQt6.QtCore import QObject, QPointF, QRect, QRectF, QSize, QSizeF, Qt, QTimer
from PyQt6.QtGui import QColor, QFontMetricsF, QGuiApplication, QImage, QImageReader, QMovie, QPainter, QPainterPath, QPen, QPolygonF

from ..scene import SceneError
from .theme import MovableWindow, advance, font, ink_on, number, shape_path

HEIGHT, PAD, PICTURE = 56.0, 18.0, (600.0, 200.0)
PULSE = 0.45  # секунд длится вспышка
GOOD = "#4fd486"


def shade(color: str | QColor, alpha: float) -> QColor:
    out = QColor(color)
    out.setAlphaF(max(0.0, min(1.0, alpha)))
    return out


class Line:
    """Ставит части блока слева направо. Без p только меряет ширину."""

    def __init__(self, block: dict, p: QPainter | None = None, x: float = PAD):
        self.block, self.p, self.x = block, p, x
        self.us, self.them, self.ink = QColor(block["color"]), QColor(block["enemy"]), QColor(block["ink"])
        self.dim = shade(self.ink, 0.72)
        self.outline = block["back"] < 50  # без подложки текст держится на обводке

    def gap(self, size: float) -> None:
        self.x += size

    def text(self, value: str, size: float, color: QColor | None = None, y: float = HEIGHT / 2, small: bool = False) -> None:
        key = "sofia" if small else self.block["font"]
        if self.p and value:
            face = font(key, size, small)
            cap = QFontMetricsF(face).capHeight()
            path = QPainterPath()
            path.addText(QPointF(self.x, y + cap / 2), face, value)
            if self.outline:
                self.p.strokePath(path, QPen(shade("#07090d", 0.85), 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            self.p.fillPath(path, color or self.ink)
        self.x += advance(key, size, value, small)

    def fill(self, path: QPainterPath, color: QColor, on: bool = True) -> None:
        """Пустая метка: только контур."""
        if not self.p:
            return
        if on:
            if self.outline:
                self.p.strokePath(path, QPen(shade("#07090d", 0.85), 3))
            self.p.fillPath(path, color)
        else:
            self.p.fillPath(path, shade("#07090d", 0.45))
            self.p.strokePath(path, QPen(shade(self.ink, 0.5), 2))

    def pip(self, style: str, color: QColor, on: bool) -> None:
        path, y = QPainterPath(), HEIGHT / 2
        if style == "bars":
            path.addPolygon(QPolygonF([QPointF(self.x + a, y + b) for a, b in ((7, -9), (32, -9), (25, 9), (0, 9), (7, -9))]))
            width = 32
        elif style == "diamonds":
            path.addPolygon(QPolygonF([QPointF(self.x + 11 + a, y + b) for a, b in ((0, -12), (12, 0), (0, 12), (-12, 0), (0, -12))]))
            width = 22
        else:
            path.addEllipse(QPointF(self.x + 10, y), 10, 10)
            width = 20
        self.fill(path, color, on)
        self.x += width + 7

    def person(self, color: QColor, on: bool) -> None:
        path, x, y = QPainterPath(), self.x, HEIGHT / 2
        path.addEllipse(QPointF(x + 9, y - 10), 6, 6)
        body = QPainterPath()
        body.addRoundedRect(QRectF(x, y - 2, 18, 18), 7, 7)
        base = QPainterPath()
        base.addRect(QRectF(x, y + 8, 18, 8))
        path.addPath(body.united(base))
        if on:
            self.fill(path, color)
        elif self.p:
            self.p.fillPath(path, shade(self.ink, 0.2))
        self.x += 23


def clock(seconds: float) -> str:
    left = math.ceil(seconds)
    return f"{left // 3600}:{left % 3600 // 60:02}:{left % 60:02}" if left >= 3600 else f"{left // 60}:{left % 60:02}"


def _series(line: Line, block: dict, data: dict) -> None:
    need = block["best"] // 2 + 1
    us, them = min(need, data["us"]), min(need, data["them"])
    if block["us_name"]:
        line.text(block["us_name"], 30, None if them < need else line.dim)
        line.gap(14)
    if block["style"] == "score":
        line.text(str(us), 44, line.us)
        line.gap(9)
        line.text(":", 34, line.dim)
        line.gap(9)
        line.text(str(them), 44, line.them)
    else:
        for i in range(need):  # серии растут от середины, как на трансляции
            line.pip(block["style"], line.us, i >= need - us)
        line.gap(7)
        line.text(f"BO{block['best']}", 20, line.dim)
        line.gap(14)
        for i in range(need):
            line.pip(block["style"], line.them, i < them)
        line.gap(-7)
    if block["them_name"]:
        line.gap(14)
        line.text(block["them_name"], 30, None if us < need else line.dim)


def _alive(line: Line, block: dict, data: dict) -> None:
    us, them, size = data["us"], data["them"], data["size"]
    if block["style"] == "numbers":
        line.text(str(us), 50, line.us)
        line.gap(9)
        line.text("v", 28, line.dim, HEIGHT / 2 + 3)
        line.gap(9)
        line.text(str(them), 50, line.them)
        return
    draw = line.person if block["style"] == "people" else lambda color, on: line.pip("bars", color, on)
    line.text(str(us), 34, line.us)
    line.gap(11)
    for i in range(size):
        draw(line.us, i >= size - us)
    line.gap(9)
    for i in range(size):
        draw(line.them, i < them)
    line.gap(6)
    line.text(str(them), 34, line.them)


def _score(line: Line, block: dict, data: dict) -> None:
    line.text(str(data["us"]), 44, line.us)
    line.gap(8)
    line.text(":", 34, line.dim)
    line.gap(8)
    line.text(str(data["them"]), 44, line.them)
    if block["history"] and data["rounds"]:
        line.gap(16)
        for won in data["rounds"][-block["rounds"]:]:  # выиграли — вверх, проиграли — вниз
            path = QPainterPath()
            path.addRect(QRectF(line.x, 11 if won else HEIGHT / 2 + 1, 8, HEIGHT / 2 - 12))
            line.fill(path, line.us if won else line.them)
            line.x += 11
        line.gap(-3)


def _challenge(line: Line, block: dict, data: dict) -> None:
    done, start = data["count"] >= block["target"], line.x
    count = "Готово" if done else f"{data['count']} / {block['target']}"
    wide = max(230.0, advance(block["font"], 27, block["title"]) + 26 + advance(block["font"], 27, count))
    line.text(block["title"], 27, y=20)
    line.x = start + wide - advance(block["font"], 27, count)
    line.text(count, 27, QColor(GOOD) if done else line.us, y=20)
    line.x = start + wide
    if line.p:
        line.p.fillRect(QRectF(start, 39, wide, 7), shade(line.ink, 0.22))
        line.p.fillRect(QRectF(start, 39, wide * min(1.0, data["count"] / block["target"]), 7), QColor(GOOD) if done else line.us)


def _label(line: Line, title: str, value: str, color: QColor | None = None) -> None:
    if title:
        line.text(title, 28, line.dim if color is None else color)
        line.gap(13)
    line.text(value, 42, color or line.us)


def _bet(line: Line, block: dict, data: dict) -> None:
    coef, state = f"×{number(float(data['coef']))}" if data["coef"] % 0.1 < 1e-6 else f"×{data['coef']:.2f}".replace(".", ","), data["state"]
    title = {"open": "Можно ставить", "placed": "Ставка", "won": "Зашла", "lost": "Не зашла", "back": "Возврат"}[state]
    line.text(title, 28, QColor(GOOD) if state == "won" else line.them if state == "lost" else line.dim)
    line.gap(13)
    if state == "won":
        line.text(f"+{number(data['win'])}", 42, QColor(GOOD))
    elif state == "lost":
        line.text(f"−{number(data['stake'])}", 42, line.them)
    else:
        line.text(number(data["stake"]), 42, line.ink)
        if state != "back":
            line.gap(11)
            line.text(coef, 34, line.us)


def hot(block: dict) -> bool:
    """Стрик разгорелся: подложка становится цветной."""
    return block["type"] == "streak" and block["data"]["count"] >= block["hot"] and block["back"] >= 50


def compose(line: Line) -> None:
    block, data = line.block, line.block["data"]
    match block["type"]:
        case "series":
            _series(line, block, data)
        case "alive":
            _alive(line, block, data)
        case "score":
            _score(line, block, data)
        case "challenge":
            _challenge(line, block, data)
        case "streak":
            fire = data["count"] >= block["hot"]
            _label(line, block["title"], str(data["count"]), ink_on(line.us) if hot(block) else line.us if fire else line.ink)
        case "bet":
            _bet(line, block, data)
        case "counter":
            _label(line, block["title"], number(data["count"]))
        case "timer":
            left = max(0.0, data["until"] - time.time()) if data["until"] else data["left"]
            _label(line, block["title"], clock(left), line.them if left <= 10 else None)
        case "text":
            line.text(block["text"] or "Текст", 38)
        case "image":
            line.text("Выбери картинку", 28, line.dim)


def picture_size(size: QSize) -> QSizeF:
    wide, high = max(1, size.width()), max(1, size.height())
    k = min(PICTURE[0] / wide, PICTURE[1] / high)
    return QSizeF(wide * k, high * k)


def block_size(block: dict) -> QSizeF:
    """Без учёта настройки размера и высоты экрана."""
    if block["type"] == "image" and block["data"].get("path"):
        return picture_size(QImageReader(block["data"]["path"]).size())
    line = Line(block)
    compose(line)
    return QSizeF(line.x + PAD, HEIGHT)


def paint_block(p: QPainter, block: dict, size: QSizeF, pulse: float = 1.0) -> None:
    """pulse: 0 — только что изменился, 1 — спокоен."""
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    rect, flash = QRectF(QPointF(0, 0), size), (1 - pulse) ** 2
    shape = shape_path(rect, block["shape"], 14 if block["shape"] != "round" else 12)
    if block["back"]:
        base = QColor(block["color"]) if hot(block) else QColor("#0c0e13")
        p.fillPath(shape, shade(base, block["back"] / 100))
        if flash:
            p.fillPath(shape, shade("#ffffff" if hot(block) else block["color"], 0.55 * flash))
    if flash:
        p.translate(rect.center())
        p.scale(1 + 0.08 * flash, 1 + 0.08 * flash)
        p.translate(-rect.center())
    compose(Line(block, p))


def block_image(block: dict, ratio: float) -> QImage:
    if block["type"] == "image" and block["data"].get("path"):
        size = picture_size(QImageReader(block["data"]["path"]).size())
    else:
        size = block_size(block)
    scale = ratio * block["size"] / 100
    image = QImage(math.ceil(size.width() * scale), math.ceil(size.height() * scale), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setOpacity(block["opacity"] / 100)
    p.scale(scale, scale)
    if block["type"] == "image" and block["data"].get("path"):
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(QPointF(0, 0), size), QImage(block["data"]["path"]))
    else:
        paint_block(p, block, size)
    p.end()
    return image


class BlockWindow(MovableWindow):
    def __init__(self, moved) -> None:
        super().__init__(moved)
        self.block: dict | None = None
        self.movie: QMovie | None = None
        self._picture: QImage | None = None
        self._path = ""
        self._base = QSizeF(1, 1)
        self._text = ""  # что показывал таймер
        self._since = -1e9
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._frame)

    def show_block(self, block: dict, shown: bool) -> None:
        old, self.block = self.block, block
        if block["type"] == "image":
            self._load(block["data"].get("path", ""))
        if block != old or block["type"] == "timer":
            self._base = block_size(block)
            if old and block["pulse"] and block["type"] != "timer" and old["data"] != block["data"]:
                self._since = time.monotonic()
                self._timer.start()
        self.setWindowOpacity(block["opacity"] / 100)
        self.refit()
        if self.isVisible() != shown:
            self.setVisible(shown)
        if self.movie:
            self.movie.setPaused(not shown)
        if not shown:
            self._timer.stop()
        if block != old:
            self.update()

    def refit(self) -> None:
        if not self.block:
            return
        area = self.area or QGuiApplication.primaryScreen().geometry()
        scale = area.height() / 1080 * self.block["size"] / 100
        size = QSize(math.ceil(self._base.width() * scale), math.ceil(self._base.height() * scale))
        if size != self.size():
            self.setFixedSize(size)
            self.update()
        self.put(self.block["x"], self.block["y"])

    def _load(self, path: str) -> None:
        if path == self._path:
            return
        self._path = path
        self.stop()
        if path.endswith((".gif", ".webp")) and QImageReader(path).supportsAnimation():
            self.movie = QMovie(path, parent=self)
            self.movie.frameChanged.connect(lambda _n: self.update())
            self.movie.start()
        elif path:
            self._picture = QImage(path)

    def stop(self) -> None:
        self._timer.stop()
        self._picture = None
        if self.movie:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None

    def tick(self) -> None:
        """Раз в четверть секунды: таймер перерисовываем, только когда сменилась цифра."""
        until = self.block and self.block["type"] == "timer" and self.block["data"]["until"]
        if until and (text := clock(max(0.0, until - time.time()))) != self._text:
            self._text = text
            self._base = block_size(self.block)
            self.refit()
            self.update()

    def _frame(self) -> None:
        if time.monotonic() - self._since >= PULSE:
            self._timer.stop()
        self.update()

    def paintEvent(self, _event) -> None:
        if not self.block:
            return
        p = QPainter(self)
        picture = self.movie.currentImage() if self.movie else self._picture
        if picture and not picture.isNull():
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(QRectF(self.rect()), picture)
        else:
            p.scale(self.width() / self._base.width(), self.height() / self._base.height())
            paint_block(p, self.block, self._base, min(1.0, (time.monotonic() - self._since) / PULSE))
        if self.movable:
            p.resetTransform()
            p.fillRect(self.rect(), QColor(255, 255, 255, 14))  # совсем прозрачное окно Windows мышью не ловит
            p.setPen(QPen(QColor("#ffb224"), 2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(self.rect().adjusted(1, 1, -1, -1))
        p.end()


class SceneLayer(QObject):
    """Держит окна блоков в согласии со сценой."""

    def __init__(self, scene, parent: QObject | None = None):
        super().__init__(parent)
        self.scene = scene
        self.windows: dict[int, BlockWindow] = {}
        self.area: QRect | None = None
        self.allowed = self.movable = False
        # Ставку, таймер и «после раунда» закрывает время, а не событие.
        self._timer = QTimer(self, interval=250)
        self._timer.timeout.connect(self._tick)

    def apply(self, area: QRect | None, movable: bool) -> None:
        self.area, self.movable = area, movable
        self.refresh()

    def allow(self, allowed: bool) -> None:
        if allowed != self.allowed:
            self.allowed = allowed
            self.refresh()

    def refresh(self) -> None:
        if not self.scene:
            return
        view = self.scene.view(sample=self.movable)
        blocks = {block["id"]: block for block in view["blocks"]}
        for block_id in [key for key in self.windows if key not in blocks]:
            window = self.windows.pop(block_id)
            window.stop()
            window.hide()
            window.deleteLater()
        timed = False
        for block_id, block in blocks.items():
            show = block.pop("show")
            timed |= block["type"] == "bet" or bool(block["type"] == "timer" and block["data"]["until"]) or (
                not isinstance(show, bool) and show > time.time())
            shown = self.allowed and view["on"] and (self.movable or (show if isinstance(show, bool) else show > time.time()))
            window = self.windows.get(block_id)
            if not window:
                if block["data"] is None:
                    continue
                window = self.windows[block_id] = BlockWindow(lambda x, y, key=block_id: self._moved(key, x, y))
            window.area = self.area
            window.set_movable(self.movable)
            if block["data"] is None:
                window.hide()
            else:
                window.show_block(block, bool(shown))
        if timed and self.allowed and view["on"]:
            self._timer.start()
        else:
            self._timer.stop()

    def _tick(self) -> None:
        self.refresh()
        for window in self.windows.values():
            window.tick()

    def _moved(self, block_id: int, x: float, y: float) -> None:
        try:
            self.scene.edit(block_id, {"x": x, "y": y})
        except SceneError:  # блок удалили в меню, пока его тащили
            self.refresh()

    def close(self) -> None:
        self._timer.stop()
        for window in self.windows.values():
            window.stop()
            window.hide()
        self.windows.clear()
