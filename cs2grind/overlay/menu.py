"""Меню во весь экран игры: без рамки и заголовка, за ним видно саму игру.

Это отдельное прозрачное окно поверх CS2, внутрь игры ничего не встраивается. В окне та же веб-страница,
что и в браузере. Если QtWebEngine не установлен, open_menu вернёт None и страница откроется в браузере.
"""
from __future__ import annotations

import logging
from typing import Callable

from PyQt6 import sip
from PyQt6.QtCore import QRect, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QStackedLayout, QWidget

log = logging.getLogger(__name__)
try:  # импорт обязан случиться до создания QApplication
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
    from PyQt6.QtWebEngineWidgets import QWebEngineView

    from .sites import SitePanel
except ImportError as exc:
    QWebEngineView, QWebEnginePage = None, object
    log.warning("Меню будет открываться в браузере: %s", exc)

LEAVE = "cs2grind:leave"  # такой заголовок страница ставит, когда нажали Esc


class MenuPage(QWebEnginePage):
    """Своя страница открывается здесь, а ссылка на чужой сайт — в соседней панели."""
    outside = pyqtSignal(QUrl)

    def __init__(self, home: QUrl, parent):
        super().__init__(parent)
        self._home = home

    def acceptNavigationRequest(self, url: QUrl, _kind, main: bool) -> bool:
        if url.scheme() not in ("http", "https") or url.authority() == self._home.authority():
            return True
        if main:
            self.outside.emit(url)
        return False


class Menu(QWidget):
    closed = pyqtSignal()
    crashed = pyqtSignal()

    def __init__(self, url: str, connect: Callable[[str], None]):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("CS2 Grind")
        self.view = QWebEngineView(self)
        self.view.setPage(MenuPage(QUrl(url), self.view))
        self.view.page().outside.connect(self.open_site)
        self._connect, self._sites = connect, None
        self.accent = "#ffb224"
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.page().setBackgroundColor(QColor(Qt.GlobalColor.transparent))
        self.view.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        # Файл сцены из мастерской ложится в «Загрузки»; без accept() движок молча отменил бы сохранение.
        self.view.page().profile().downloadRequested.connect(lambda item: item.accept())
        self.view.titleChanged.connect(self._on_title)
        self.view.renderProcessTerminated.connect(lambda *_: self.crashed.emit())
        self._layout = QStackedLayout(self)
        self._layout.addWidget(self.view)
        self.view.setUrl(QUrl(url))

    def open(self, area: QRect) -> None:
        # На пиксель ниже экрана: окно точно во весь экран Windows считает полноэкранным, и прозрачность пропадает.
        self.setGeometry(area.adjusted(0, 0, 0, -1))
        self.show()
        self.raise_()
        self.activateWindow()
        self.view.setFocus()

    def open_site(self, url: QUrl) -> None:
        if not self._sites:
            self._sites = SitePanel(self, self._connect)
            self._sites.left.connect(self.close_site)
            self._layout.addWidget(self._sites)
        self._layout.setCurrentWidget(self._sites)
        self._sites.open(url, self.accent)

    def close_site(self) -> None:
        if self._sites:
            self._layout.setCurrentWidget(self.view)
            self._sites.stop()
            self.view.setFocus()

    def leave(self) -> None:
        """Прячем, а не закрываем: следующее открытие мгновенное и на том же месте."""
        if self.isVisible():
            self.hide()
            self.close_site()
            self.closed.emit()

    def shutdown(self) -> None:
        """Страницу удаляем сразу: если она переживёт профиль браузера, программа упадёт при выходе."""
        self.hide()
        self.close_site()
        sip.delete(self.view)
        self.deleteLater()

    def _on_title(self, title: str) -> None:
        if title == LEAVE:
            self.leave()

    def closeEvent(self, event) -> None:  # Alt+F4 прячет меню, а не ломает его
        event.ignore()
        self.leave()


def open_menu(url: str, connect: Callable[[str], None]) -> Menu | None:
    return Menu(url, connect) if QWebEngineView else None
