from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import QByteArray, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPainter, QPolygonF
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
ACCENTS = {"amber": "#ffb224", "ice": "#6fd0ff", "lime": "#b6ea4a", "rose": "#ff7f9f", "white": "#f2f1ec"}
BG = QColor(16, 20, 27, 238)
TRACK = QColor("#364257")
INK = QColor("#14110a")
TEXT = QColor("#f2f1ec")
MUTED = QColor("#aeb9c9")
GOOD = QColor("#58d68d")
BAD = QColor("#ff6b63")
MARGIN = 24

_families = {"body": "Segoe UI", "display": "Segoe UI"}


def load_fonts() -> None:
    """Вызывается после создания QApplication."""
    for key, names in {
        "body": ("SofiaSans_400Regular.ttf", "SofiaSans_700Bold.ttf"),
        "display": ("SofiaSansExtraCondensed_700Bold.ttf", "SofiaSansExtraCondensed_900Black.ttf"),
    }.items():
        for name in names:
            found = QFontDatabase.applicationFontFamilies(
                QFontDatabase.addApplicationFont(str(WEB / "fonts" / name)))
            if found:
                _families[key] = found[0]


def font(size: float, bold: bool = False, display: bool = False) -> QFont:
    f = QFont(_families["display" if display else "body"])
    f.setPixelSize(max(1, round(size)))
    f.setWeight(QFont.Weight.Black if display else QFont.Weight.Bold if bold else QFont.Weight.Normal)
    return f


def text(p: QPainter, rect: QRectF, value: str, size: float, color: QColor, bold=False,
         align=Qt.AlignmentFlag.AlignLeft, display=False) -> float:
    """Рисует строку и возвращает её ширину."""
    p.setFont(font(size, bold, display))
    p.setPen(color)
    value = p.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, int(rect.width()) + 1)
    p.drawText(rect, int(align | Qt.AlignmentFlag.AlignVCenter), value)
    return p.fontMetrics().horizontalAdvance(value)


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


def slanted(rect: QRectF, cut: float, left: bool = False) -> QPolygonF:
    """Прямоугольник со скошенным правым краем (и левым, если нужно)."""
    return QPolygonF([
        QPointF(rect.left() + (cut if left else 0), rect.top()), QPointF(rect.right(), rect.top()),
        QPointF(rect.right() - cut, rect.bottom()), QPointF(rect.left(), rect.bottom()),
    ])


def number(value: int) -> str:
    return f"{value:,}".replace(",", "\u00a0")


class OverlayWindow(QWidget):
    """Прозрачное окно поверх всех, которое не забирает фокус у игры."""

    def __init__(self, click_through: bool = True):
        super().__init__(None)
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

    def place(self, position: str, margin: int = MARGIN) -> None:
        area = QGuiApplication.primaryScreen().geometry()
        vertical, _, horizontal = position.partition("-")
        x = {
            "left": area.left() + margin, "right": area.right() - self.width() - margin,
        }.get(horizontal, area.center().x() - self.width() // 2)
        y = area.top() + margin if vertical == "top" else area.bottom() - self.height() - margin
        self.move(x, y)
