from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPainter
from PyQt6.QtWidgets import QWidget

STYLES = {
    "bronze": ("#c98a5a", "Бронза"), "silver": ("#b9c4cf", "Серебро"), "gold": ("#f2c14e", "Золото"),
    "platinum": ("#7fd6d0", "Платина"), "diamond": ("#8fb8ff", "Алмаз"),
    "common": ("#aab4bd", "Обычное"), "rare": ("#4b9bff", "Редкое"), "epic": ("#b36bff", "Эпическое"),
    "legendary": ("#ffb02e", "Легендарное"), "mythic": ("#ff4d5e", "Мифическое"),
}
BG = QColor(14, 18, 22, 225)
TEXT = QColor("#f1f4f6")
MUTED = QColor("#9aa7b2")
ACCENT = QColor("#f2c14e")
GOOD = QColor("#7bd88f")

POSITIONS = {
    "top-left": "Слева сверху", "top-center": "Сверху по центру", "top-right": "Справа сверху",
    "bottom-left": "Слева снизу", "bottom-center": "Снизу по центру", "bottom-right": "Справа снизу",
}
MARGIN = 24


def font(size: float, bold: bool = False) -> QFont:
    f = QFont("Segoe UI")
    f.setPixelSize(max(1, round(size)))
    f.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    return f


def text(p: QPainter, rect: QRectF, value: str, size: float, color: QColor, bold=False,
         align=Qt.AlignmentFlag.AlignLeft) -> None:
    p.setFont(font(size, bold))
    p.setPen(color)
    value = p.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, int(rect.width()))
    p.drawText(rect, int(align | Qt.AlignmentFlag.AlignVCenter), value)


def number(value: int) -> str:
    return f"{value:,}".replace(",", "\u202f")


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

    def place(self, position: str) -> None:
        area = QGuiApplication.primaryScreen().geometry()
        vertical, _, horizontal = position.partition("-")
        x = {
            "left": area.left() + MARGIN, "right": area.right() - self.width() - MARGIN,
        }.get(horizontal, area.center().x() - self.width() // 2)
        y = area.top() + MARGIN if vertical == "top" else area.bottom() - self.height() - MARGIN
        self.move(x, y)
