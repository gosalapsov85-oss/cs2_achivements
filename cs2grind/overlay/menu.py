"""Меню во весь экран игры: без рамки и заголовка, за ним видно саму игру.

Это отдельное прозрачное окно поверх CS2, внутрь игры ничего не встраивается. В окне та же веб-страница,
что и в браузере. Если QtWebEngine не установлен, open_menu вернёт None и страница откроется в браузере.
"""
from __future__ import annotations

import logging

from PyQt6 import sip
from PyQt6.QtCore import QRect, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from .theme import OverlayWindow

log = logging.getLogger(__name__)
try:  # импорт обязан случиться до создания QApplication
    from PyQt6.QtWebEngineCore import QWebEngineSettings
    from PyQt6.QtWebEngineWidgets import QWebEngineView
except ImportError as exc:
    QWebEngineView = None
    log.warning("Меню будет открываться в браузере: %s", exc)

LEAVE = "cs2grind:leave"  # такой заголовок страница ставит, когда нажали Esc


class Menu(QWidget):
    closed = pyqtSignal()
    crashed = pyqtSignal()

    def __init__(self, url: str):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("CS2 Grind")
        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.page().setBackgroundColor(QColor(Qt.GlobalColor.transparent))
        self.view.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.view.titleChanged.connect(self._on_title)
        self.view.renderProcessTerminated.connect(lambda *_: self.crashed.emit())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self.view.setUrl(QUrl(url))

    def open(self, area: QRect) -> None:
        # На пиксель ниже экрана: окно точно во весь экран Windows считает полноэкранным, и прозрачность пропадает.
        self.setGeometry(area.adjusted(0, 0, 0, -1))
        self.show()
        self.raise_()
        self.activateWindow()
        self.view.setFocus()

    def leave(self) -> None:
        """Прячем, а не закрываем: следующее открытие мгновенное и на том же месте."""
        if self.isVisible():
            self.hide()
            self.closed.emit()

    def shutdown(self) -> None:
        """Страницу удаляем сразу: если она переживёт профиль браузера, программа упадёт при выходе."""
        self.hide()
        sip.delete(self.view)
        self.deleteLater()

    def _on_title(self, title: str) -> None:
        if title == LEAVE:
            self.leave()

    def closeEvent(self, event) -> None:  # Alt+F4 прячет меню, а не ломает его
        event.ignore()
        self.leave()


class Stage(OverlayWindow):
    """Прозрачный экран поверх игры: апгрейд по клавише, колесо, аукцион. Клики проходят в игру."""

    wanted = pyqtSignal(str)

    def __init__(self, url: str):
        super().__init__(click_through=True)
        self.want = ""
        self.view = QWebEngineView(self)
        self.view.page().setBackgroundColor(QColor(Qt.GlobalColor.transparent))
        self.view.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.view.titleChanged.connect(self._on_title)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self.view.setUrl(QUrl(url))

    def _on_title(self, title: str) -> None:
        """Страница сама говорит, есть ли ей что показать: stage:quick, stage:fun или stage:."""
        if title.startswith("stage:") and title[6:] != self.want:
            self.want = title[6:]
            self.wanted.emit(self.want)

    def cover(self, area: QRect) -> None:
        self.setGeometry(area.adjusted(0, 0, 0, -1))  # на пиксель меньше экрана, см. Menu.open

    shutdown = Menu.shutdown


def open_stage(url: str) -> Stage | None:
    return Stage(url) if QWebEngineView else None


def open_menu(url: str) -> Menu | None:
    return Menu(url) if QWebEngineView else None
