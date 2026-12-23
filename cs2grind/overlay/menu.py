"""Меню (кейсы, магазин, настройки) окном поверх игры.

Внутри та же веб-страница, что и в браузере. Если QtWebEngine не установлен, open_menu вернёт None
и страница откроется в обычном браузере.
"""
from __future__ import annotations

import logging

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication, QIcon
from PyQt6.QtWidgets import QVBoxLayout, QWidget

try:  # импорт обязан случиться до создания QApplication
    from PyQt6.QtWebEngineCore import QWebEngineSettings
    from PyQt6.QtWebEngineWidgets import QWebEngineView
except ImportError as exc:
    QWebEngineView = None
    logging.getLogger(__name__).warning("Меню будет открываться в браузере: %s", exc)


class Menu(QWidget):
    closed = pyqtSignal()

    def __init__(self, url: str, icon: QIcon):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)  # вкладка Chromium не висит в памяти во время игры
        self.setWindowTitle("CS2 Grind")
        self.setWindowIcon(icon)
        self.setStyleSheet("background: #171c25")
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1240, area.width() - 80), min(860, area.height() - 80))
        self.move(area.center() - self.rect().center())
        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.page().setBackgroundColor(QColor("#171c25"))
        self.view.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self.view.setUrl(QUrl(url))

    def page_hash(self) -> str:
        return self.view.url().fragment()

    def closeEvent(self, event) -> None:
        self.closed.emit()
        super().closeEvent(event)


def open_menu(url: str, icon: QIcon) -> Menu | None:
    return Menu(url, icon) if QWebEngineView else None
