"""Сайты с серверами прямо в меню: обычный браузер на движке QtWebEngine.

Ссылки на вход (steam://connect и похожие) сам не открывает: их разбирает servers.py.
"""
from __future__ import annotations

import threading
from typing import Callable

from PyQt6 import sip
from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QGuiApplication, QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..home import home_dir
from ..servers import ServerError, parse

LOADING = "Загружаю"
WEB = ("http", "https", "about", "data", "blob")
STYLE = """
#panel {{ background: #10141b; }}
QLabel {{ color: #f2f1ec; font: 600 15px 'Segoe UI'; padding: 0 10px; }}
#note {{ color: {accent}; }}
QPushButton {{ color: #f2f1ec; background: #2c3647; border: 0; padding: 0 16px; min-height: 40px; font: 700 15px 'Segoe UI'; }}
QPushButton:hover {{ background: #3b4960; }}
QPushButton:disabled {{ color: #6b7689; }}
#join, #close {{ background: {accent}; color: #14110a; }}
"""


class SitePage(QWebEnginePage):
    def __init__(self, profile: QWebEngineProfile, parent, go: Callable[[QUrl], None] | None, special: Callable[[QUrl], None]):
        """go задан у окон, которые сайт хочет открыть отдельно: их адрес уходит в основное."""
        super().__init__(profile, parent)
        self._go, self._special = go, special

    def acceptNavigationRequest(self, url: QUrl, _kind, _main) -> bool:
        if url.scheme() not in WEB:
            self._special(url)
            return False
        if self._go and url.scheme() in ("http", "https"):
            self._go(url)
            return False
        return True

    def createWindow(self, _kind) -> QWebEnginePage:
        popup = SitePage(self.profile(), self, self.setUrl, self._special)
        return popup


class SitePanel(QWidget):
    left = pyqtSignal()
    _failed = pyqtSignal(str)

    def __init__(self, parent: QWidget, connect: Callable[[str], None]):
        super().__init__(parent)
        self.setObjectName("panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._connect = connect
        self.profile = QWebEngineProfile("sites", self)  # вход на сайты запоминается между запусками
        folder = home_dir() / "browser"
        self.profile.setPersistentStoragePath(str(folder))
        self.profile.setCachePath(str(folder / "cache"))
        self.view: QWebEngineView | None = None
        self._address, self._note, self._join = QLabel(), QLabel(objectName="note"), QPushButton(objectName="join")
        self._address.setTextFormat(Qt.TextFormat.PlainText)
        self._note.setTextFormat(Qt.TextFormat.PlainText)
        self._back = self._button("Назад", lambda: self.view.back())
        self._bar = QHBoxLayout()
        self._bar.setContentsMargins(10, 10, 10, 10)
        self._bar.setSpacing(6)
        close = self._button("К меню  Esc", self.left.emit)
        close.setObjectName("close")
        for widget in (self._back, self._button("Обновить", lambda: self.view.reload())):
            self._bar.addWidget(widget)
        self._bar.addWidget(self._address)
        self._bar.addStretch(1)
        for widget in (self._note, self._join, self._button("Открыть в браузере", self._outside), close):
            self._bar.addWidget(widget)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._layout.addLayout(self._bar)
        self._join.hide()
        self._join.clicked.connect(lambda: self._enter(self._copied))
        self._copied = ""
        self._failed.connect(self._note.setText)
        QGuiApplication.clipboard().dataChanged.connect(self._on_copy)
        QShortcut(QKeySequence("Escape"), self, self.left.emit, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def _button(self, text: str, action: Callable[[], None]) -> QPushButton:
        button = QPushButton(text)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda: action())
        return button

    def open(self, url: QUrl, accent: str) -> None:
        self.setStyleSheet(STYLE.format(accent=accent))
        self.stop()
        self.view = QWebEngineView(self)
        page = SitePage(self.profile, self.view, None, self._on_special)
        page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)  # кнопки «Скопировать IP»
        self.view.setPage(page)
        self.view.urlChanged.connect(self._on_url)
        self.view.loadFinished.connect(self._on_loaded)
        self.view.renderProcessTerminated.connect(lambda *_: self._note.setText("Страница упала. Нажмите «Обновить»"))
        self._layout.addWidget(self.view, 1)
        self._note.setText(LOADING)
        self._join.hide()
        self.view.setUrl(url)
        self.view.setFocus()

    def stop(self) -> None:
        """Закрываем страницу целиком: видео и скрипты сайта не должны отнимать кадры у игры."""
        if self.view:
            view, self.view = self.view, None
            self._layout.removeWidget(view)
            sip.delete(view)

    def _on_url(self, url: QUrl) -> None:
        self._address.setText(f"{'' if url.scheme() == 'https' else 'Без защиты: '}{url.host()}")
        self._back.setEnabled(self.view.history().canGoBack())

    def _on_loaded(self, good: bool) -> None:
        if self._note.text() == LOADING:  # переход по ссылке Steam движок тоже считает неудачной загрузкой
            self._note.setText("" if good else "Сайт не открылся. Попробуйте в браузере")

    def _on_special(self, url: QUrl) -> None:
        text = url.toString()
        if url.scheme() == "steam" and "connect" in text:
            self._enter(text)
        else:
            self._note.setText("Этой ссылке нужна отдельная программа. Откройте сайт в браузере")

    def _on_copy(self) -> None:
        """Скопировали адрес кнопкой на сайте: предлагаем зайти."""
        if not self.view or not self.isVisible():
            return
        text = QGuiApplication.clipboard().text()
        try:
            host, port, _ = parse(text)
        except ServerError:
            return
        self._copied = text
        self._join.setText(f"Зайти на {host}:{port}")
        self._join.show()

    def _enter(self, text: str) -> None:
        self._note.setText("Подключаюсь")

        def work() -> None:  # имя сервера ищется в сети, окно ждать не должно
            try:
                self._connect(text)
            except ServerError as error:
                self._failed.emit(str(error))

        threading.Thread(target=work, daemon=True).start()

    def _outside(self) -> None:
        QDesktopServices.openUrl(self.view.url())
