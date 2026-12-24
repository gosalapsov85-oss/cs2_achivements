"""Связывает очередь движка с окнами. Все виджеты живут в главном потоке."""
from __future__ import annotations

import queue
import signal
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, QPoint, QRectF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ..config import Config
from ..engine import Engine
from ..preview import Previewer
from .hotkeys import Hotkeys
from .hud import Hud
from .menu import Menu, open_menu
from .popups import Popups
from .samples import render
from .sound import Sounds
from .theme import icon, load_fonts, shape_path


class Overlay(QObject):
    preview_asked = pyqtSignal()

    def __init__(self, engine: Engine, config: Config, sounds: Path, profile_url: str, previewer: Previewer | None = None):
        super().__init__()
        self.engine, self.config, self.profile_url = engine, config, profile_url
        load_fonts()
        cfg = config.section("overlay")
        self.sounds = Sounds(sounds, self)
        self.hud = Hud(cfg["click_through"])
        self.popups = Popups()
        self.popups.on_show = self.sounds.play
        self.hud.dragged.connect(self._on_dragged)
        self.menu_window: Menu | None = None
        self._menu_page = "cases"
        self._position = cfg["position"]
        self.visible = True
        if previewer:  # сигнал из потока Flask доставляется в главный поток
            self.preview_asked.connect(previewer.run_pending)
            previewer.wake = self.preview_asked.emit
            previewer.painter = render

        self.channel = engine.bus.subscribe()
        self._save_timer = QTimer(self, interval=400, singleShot=True)
        self._save_timer.timeout.connect(self._save)
        self._unsaved = False
        self._drain_timer = QTimer(self, interval=30)
        self._drain_timer.timeout.connect(self.drain)
        self._drain_timer.start()
        # Игра может перекрыть оверлей при смене режима экрана, поэтому изредка поднимаем его.
        self._raise_timer = QTimer(self, interval=3000)
        self._raise_timer.timeout.connect(self._raise)
        self._raise_timer.start()

        self.hotkeys = Hotkeys(config.section("hotkeys"), self)
        self.hotkeys.pressed.connect(self._on_hotkey)
        self._build_tray()
        self.apply()
        self.hud.set_state(engine.snapshot())
        self.hud.show()

    def _build_tray(self) -> None:
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillPath(shape_path(QRectF(2, 4, 60, 56), "slanted", 12), QColor("#ffb224"))
        icon(p, QRectF(8, 10, 44, 44), "two-coins", QColor("#14110a"))
        p.end()
        self.icon = QIcon(pixmap)
        self.tray = QSystemTrayIcon(self.icon, self)
        self.tray.setToolTip("CS2 Grind Overlay")
        self.menu = QMenu()
        for label, action in (
            ("Показать или скрыть", self.toggle_overlay), ("Меню", self.toggle_menu),
            ("Открыть в браузере", self.open_browser), ("Выход", QApplication.quit),
        ):
            item = QAction(label, self.menu)
            item.triggered.connect(lambda _=False, fn=action: fn())
            self.menu.addAction(item)
        self.tray.setContextMenu(self.menu)
        self.tray.show()

    # ---------- события движка ----------
    def drain(self) -> None:
        dirty = False
        for _ in range(100):
            try:
                event = self.channel.get_nowait()
            except queue.Empty:
                break
            if event["type"] == "config":
                self._on_config()
            elif self.visible:
                self._show_event(event)
            dirty = True
        if dirty:
            self.hud.set_state(self.engine.snapshot())

    def _show_event(self, event: dict) -> None:
        kind = event["type"]
        if kind == "credit":
            self.hud.add_credit(event["amount"], event["reason"])
            if event["amount"] > 0:
                self.sounds.play("credit")
        elif kind == "achievement" and self._cards_on():
            self.popups.push(event)
        elif kind == "mission" and event["state"] != "failed" and self._cards_on():
            done = event["state"] == "done"
            self.popups.push({
                "style": "mission", "icon": "on-target", "title": event["title"], "reward": event["reward"],
                "label": "Задание выполнено" if done else "Новое задание",
                "description": "Награда зачислена" if done else f"Успейте {event['scope_label']}",
                "sound": "mission_done" if done else "mission",
            })

    def _cards_on(self) -> bool:
        return self.config.section("overlay")["popups"]

    def _on_config(self) -> None:
        """Настройки поменяли в меню."""
        cfg = self.config.section("overlay")
        if cfg["position"] == "custom" and self._position != "custom":  # панель остаётся там, где стояла
            self.change({"x": self.hud.x(), "y": self.hud.y()})
        else:
            self.apply()

    def _raise(self) -> None:
        if self.menu_window:
            return  # не перекрываем меню
        for window in (self.hud, self.popups):
            if window.isVisible():
                window.raise_()

    # ---------- действия ----------
    def _on_hotkey(self, name: str) -> None:
        {
            "toggle_overlay": self.toggle_overlay, "settings": self.toggle_menu,
            "click_through": self.toggle_click_through,
        }[name]()

    def toggle_overlay(self) -> None:
        self.visible = not self.visible
        self.hud.setVisible(self.visible)
        if not self.visible:
            self.popups.clear()

    def toggle_click_through(self) -> None:
        self.change({"click_through": not self.config.section("overlay")["click_through"]})

    def open_browser(self) -> None:
        QDesktopServices.openUrl(QUrl(self.profile_url))

    def toggle_menu(self) -> None:
        if self.menu_window:
            self.menu_window.close()
            return
        self.menu_window = open_menu(f"{self.profile_url}/?menu=1#{self._menu_page}", self.icon)
        if not self.menu_window:
            self.open_browser()
            return
        self.menu_window.closed.connect(self._on_menu_closed)
        self.menu_window.show()
        self.menu_window.activateWindow()

    def _on_menu_closed(self) -> None:
        self._menu_page = self.menu_window.page_hash() or "cases"
        self.menu_window = None
        self.hud.set_state(self.engine.snapshot())  # если окно закрыли посреди прокрутки

    def _on_dragged(self, pos: QPoint) -> None:
        self.change({"position": "custom", "x": pos.x(), "y": pos.y()})

    def change(self, values: dict) -> None:
        self._unsaved = True
        self._save_timer.start()
        self.config.update("overlay", save=False, **values)
        self.apply()

    def _save(self) -> None:
        if self._unsaved:
            self._unsaved = False
            self.config.update("overlay")

    def apply(self) -> None:
        cfg = self.config.section("overlay")
        self._position = cfg["position"]
        if self.hud.movable == cfg["click_through"]:
            self.hud.movable = not cfg["click_through"]
            self.hud.set_click_through(cfg["click_through"])
        look = self.config.section("look")
        self.hud.apply(cfg, look["hud"])
        self.popups.apply(cfg, look["cards"])
        self.sounds.set_volume(cfg["volume"] if cfg["sound"] else 0)

    def close(self) -> None:
        if self.menu_window:
            self.menu_window.close()
        self._save()
        self.hotkeys.stop()
        self.engine.bus.unsubscribe(self.channel)
        self.tray.hide()


def run_overlay(engine: Engine, config: Config, sounds: Path, profile_url: str, previewer: Previewer) -> int:
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    overlay = Overlay(engine, config, sounds, profile_url, previewer)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    code = app.exec()
    overlay.close()
    return code
