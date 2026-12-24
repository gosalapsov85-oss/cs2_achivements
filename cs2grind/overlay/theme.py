"""Шрифты, иконки, формы и прозрачное окно."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QByteArray, QPoint, QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPolygonF
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QWidget

WEB = Path(__file__).resolve().parents[1] / "web"  # шрифты и иконки общие с веб-меню

# Те же цвета, что в web/style.css.
STYLES = {
    "bronze": ("#cf8a55", "Бронза"), "silver": ("#c3ccd8", "Серебро"), "gold": ("#ffc93c", "Золото"),
    "platinum": ("#67dccb", "Платина"), "diamond": ("#86aaff", "Алмаз"),
    "common": ("#b0c3d9", "Обычное"), "rare": ("#5b7bff", "Редкое"), "epic": ("#b05cff", "Эпическое"),
    "legendary": ("#ffb224", "Легендарное"), "mythic": ("#f4484f", "Мифическое"),
}

# ключ: (файлы, множитель размера, жирность). Множитель выравнивает высоту букв разных шрифтов.
_FONTS = {
    "narrow": (("SofiaSansExtraCondensed_700Bold.ttf", "SofiaSansExtraCondensed_900Black.ttf"), 1.0, QFont.Weight.Black),
    "sofia": (("SofiaSans_400Regular.ttf", "SofiaSans_700Bold.ttf"), 0.82, QFont.Weight.Bold),
    "tektur": (("Tektur_700Bold.ttf",), 0.76, QFont.Weight.Bold),
    "pixel": (("Handjet_700Bold.ttf",), 1.0, QFont.Weight.Bold),
    "mono": (("JetBrainsMono_700Bold.ttf",), 0.72, QFont.Weight.Bold),
    "russo": (("RussoOne_400Regular.ttf",), 0.76, QFont.Weight.Normal),
    "wide": (("Unbounded_700Bold.ttf",), 0.62, QFont.Weight.Bold),
    "dela": (("DelaGothicOne_400Regular.ttf",), 0.70, QFont.Weight.Normal),
    "yeseva": (("YesevaOne_400Regular.ttf",), 0.80, QFont.Weight.Normal),
    "block": (("RubikMonoOne_400Regular.ttf",), 0.60, QFont.Weight.Normal),
    "jost": (("Jost_700Bold.ttf",), 0.80, QFont.Weight.Bold),
    "system": ((), 0.76, QFont.Weight.Bold),
}
_families: dict[str, str] = {}


def load_fonts() -> None:
    """Вызывается после создания QApplication."""
    if _families:
        return
    for key, (files, _, _) in _FONTS.items():
        _families[key] = "Segoe UI"
        for name in files:
            found = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(WEB / "fonts" / name)))
            if found:
                _families[key] = found[0]


@lru_cache(maxsize=256)
def font(key: str, size: float, small: bool = False) -> QFont:
    """Размер задаётся в единицах узкого шрифта, small — для подписей."""
    _, factor, weight = _FONTS[key]
    f = QFont(_families.get(key, "Segoe UI"))
    f.setPixelSize(max(1, round(size * (factor / 0.82 if small else factor))))
    f.setWeight(QFont.Weight.Normal if small and key in ("sofia", "system") else weight)
    return f


def advance(key: str, size: float, value: str, small: bool = False) -> float:
    return QFontMetricsF(font(key, size, small)).horizontalAdvance(value)


@lru_cache(maxsize=1)
def _icons() -> dict:
    return json.loads((WEB / "icons.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=128)
def _renderer(name: str, color: str) -> QSvgRenderer:
    path = _icons().get(name) or _icons()["coins"]
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><path fill="{color}" d="{path}"/></svg>'
    return QSvgRenderer(QByteArray(svg.encode()))


def icon(p: QPainter, rect: QRectF, name: str, color: QColor) -> None:
    _renderer(name, color.name()).render(p, rect)


def ink_on(color: QColor) -> QColor:
    """Читаемый цвет текста на заданном фоне."""
    light = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
    return QColor("#14110a") if light > 125 else QColor("#ffffff")


def shape_path(rect: QRectF, shape: str, corner: float, mirror: bool = False) -> QPainterPath:
    path = QPainterPath()
    corner = min(corner, rect.height() / 2 if shape != "slanted" else rect.width() / 2, rect.width() / 2)
    left, top, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
    if shape == "round":
        path.addRoundedRect(rect, corner, corner)
    elif shape == "slanted" and corner:
        points = [(left + corner, top), (right, top), (right, bottom), (left, bottom)] if mirror else [
            (left, top), (right, top), (right - corner, bottom), (left, bottom)]
        path.addPolygon(QPolygonF([QPointF(*xy) for xy in points]))
        path.closeSubpath()
    elif shape == "cut" and corner:
        points = [(left + corner, top), (right, top), (right, bottom - corner), (right - corner, bottom), (left, bottom),
                  (left, top + corner)]
        path.addPolygon(QPolygonF([QPointF(*xy) for xy in points]))
        path.closeSubpath()
    else:
        path.addRect(rect)
    return path


def paint_pattern(p: QPainter, rect: QRectF, kind: str, color: QColor) -> None:
    """Обрезку по форме делает вызывающий."""
    if kind == "none":
        return
    tone = QColor(color)
    tone.setAlpha(26)
    p.setPen(Qt.PenStyle.NoPen)
    if kind == "scan":
        y = rect.top()
        while y < rect.bottom():
            p.fillRect(QRectF(rect.left(), y, rect.width(), 1), tone)
            y += 3
    elif kind == "dots":
        tone.setAlpha(42)
        p.setBrush(tone)
        for row in range(int(rect.height() // 8) + 1):
            for column in range(int(rect.width() // 8) + 1):
                p.drawEllipse(QPointF(rect.left() + 4 + column * 8, rect.top() + 4 + row * 8), 1, 1)
    elif kind == "diagonal":
        p.setBrush(tone)
        x = rect.left() - rect.height()
        while x < rect.right():
            p.drawPolygon(QPolygonF([QPointF(x, rect.bottom()), QPointF(x + rect.height(), rect.top()),
                                     QPointF(x + rect.height() + 6, rect.top()), QPointF(x + 6, rect.bottom())]))
            x += 14
    elif kind == "grid":
        x, y = rect.left(), rect.top()
        while x < rect.right():
            p.fillRect(QRectF(x, rect.top(), 1, rect.height()), tone)
            x += 12
        while y < rect.bottom():
            p.fillRect(QRectF(rect.left(), y, rect.width(), 1), tone)
            y += 12


def number(value: float) -> str:
    text = f"{value:,}" if isinstance(value, int) else f"{value:,.1f}".removesuffix(".0")
    return text.replace(",", "\u00a0").replace(".", ",")


class OverlayWindow(QWidget):
    """Прозрачное окно поверх всех, которое не забирает фокус у игры."""

    def __init__(self, click_through: bool = True):
        super().__init__(None)
        self.area: QRect | None = None  # окно игры; None — весь экран
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._apply_flags(click_through)

    def _apply_flags(self, click_through: bool) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
        )
        if click_through:
            flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)

    def set_click_through(self, enabled: bool) -> None:
        visible = self.isVisible()
        self._apply_flags(enabled)  # Qt при смене флагов прячет окно
        self.setVisible(visible)

    def place(self, position: str, margin: int) -> None:
        area = self.area or QGuiApplication.primaryScreen().geometry()
        vertical, _, horizontal = position.partition("-")
        x = {
            "left": area.left() + margin, "right": area.right() - self.width() - margin,
        }.get(horizontal, area.center().x() - self.width() // 2)
        y = area.top() + margin if vertical == "top" else area.bottom() - self.height() - margin
        self.move(x, y)


class MovableWindow(OverlayWindow):
    """Окно, которое можно перетащить мышью после F7. Место хранится долями свободного экрана."""

    def __init__(self, moved: Callable[[float, float], None] = lambda x, y: None):
        super().__init__(click_through=True)
        self.moved = moved
        self.movable = False
        self._drag_from: QPoint | None = None

    def set_movable(self, movable: bool) -> None:
        if movable != self.movable:
            self.movable = movable
            self.set_click_through(not movable)

    def _room(self) -> tuple[QRect, int, int]:
        area = self.area or QGuiApplication.primaryScreen().geometry()
        return area, max(0, area.width() - self.width()), max(0, area.height() - self.height())

    def put(self, x: float, y: float) -> None:
        if self._drag_from is None:
            area, wide, high = self._room()
            self.move(area.left() + round(x * wide), area.top() + round(y * high))

    def mousePressEvent(self, event) -> None:
        self._drag_from = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, _event) -> None:
        if self._drag_from is None:
            return
        self._drag_from = None
        area, wide, high = self._room()
        x, y = (self.x() - area.left()) / max(1, wide), (self.y() - area.top()) / max(1, high)
        self.moved(round(min(1.0, max(0.0, x)), 4), round(min(1.0, max(0.0, y)), 4))
