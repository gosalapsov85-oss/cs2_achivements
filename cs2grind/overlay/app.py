"""Связывает очередь движка с окнами. Все виджеты живут в главном потоке."""
from __future__ import annotations

import queue
import signal
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, QPoint, Qt, QTimer, QUrl
from PyQt6.QtGui import QAction, QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ..config import Config
from ..debug import preview
from ..engine import Engine
from .hotkeys import Hotkeys
from .hud import Hud
from .popups import Popups
from .settings import SettingsDialog
from .sound import Sounds
from .theme import ACCENT, font


class Overlay(QObject):
    def __init__(self, engine: Engine, config: Config, sounds: Path, profile_url: str):
        super().__init__()
        self.engine, self.config, self.profile_url = engine, config, profile_url
        cfg = config.section("overlay")
        self.sounds = Sounds(sounds, self)
        self.hud = Hud(cfg["click_through"])
        self.popups = Popups()
        self.popups.on_show = self.sounds.play
        self.hud.dragged.connect(self._on_dragged)
        self.settings: SettingsDialog | None = None
        self.visible = True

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
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ACCENT)
        p.drawEllipse(4, 4, 56, 56)
        p.setPen(QColor("#14181c"))
        p.setFont(font(36, True))
        p.drawText(pixmap.rect(), int(Qt.AlignmentFlag.AlignCenter), "G")
        p.end()
        self.tray = QSystemTrayIcon(QIcon(pixmap), self)
        self.tray.setToolTip("CS2 Grind Overlay")
        self.menu = QMenu()
        for label, action in (
            ("Показать или скрыть", self.toggle_overlay), ("Настройки", self.open_settings),
            ("Профиль", self.open_profile), ("Выход", QApplication.quit),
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
            if event["type"] == "credit" and self.visible:
                self.hud.add_credit(event["amount"], event["reason"])
                self.sounds.play("credit")
            elif event["type"] == "achievement" and self.visible:
                if self.config.section("overlay")["popups"]:
                    self.popups.push(event)
            dirty = True
        if dirty:
            self.hud.set_state(self.engine.snapshot())

    def _raise(self) -> None:
        for window in (self.hud, self.popups):
            if window.isVisible():
                window.raise_()

    # ---------- действия ----------
    def _on_hotkey(self, name: str) -> None:
        {
            "toggle_overlay": self.toggle_overlay, "settings": self.open_settings,
            "click_through": self.toggle_click_through,
        }[name]()

    def toggle_overlay(self) -> None:
        self.visible = not self.visible
        self.hud.setVisible(self.visible)
        if not self.visible:
            self.popups.clear()

    def toggle_click_through(self) -> None:
        self.change({"click_through": not self.config.section("overlay")["click_through"]})

    def open_profile(self) -> None:
        QDesktopServices.openUrl(QUrl(self.profile_url))

    def open_settings(self) -> None:
        if self.settings and self.settings.isVisible():
            self.settings.close()
            return
        self.settings = SettingsDialog(
            self.config, lambda: self.popups.push(preview("legendary")), self.open_profile,
            lambda: self.engine.submit("reset"),
        )
        self.settings.changed.connect(self.change)
        self.settings.show()
        self.settings.activateWindow()

    def _on_dragged(self, pos: QPoint) -> None:
        self.change({"position": "custom", "x": pos.x(), "y": pos.y()})

    def change(self, values: dict) -> None:
        if values.get("position") == "custom" and "x" not in values:
            values = {**values, "x": self.hud.x(), "y": self.hud.y()}
        old = self.config.section("overlay")["click_through"]
        self._unsaved = True
        self._save_timer.start()  # ползунки не должны писать файл на каждый пиксель
        self.config.update("overlay", save=False, **values)
        if values.get("click_through", old) != old:
            self.hud.movable = not values["click_through"]
            self.hud.set_click_through(values["click_through"])
        self.apply()
        if self.settings:
            self.settings.sync()

    def _save(self) -> None:
        if self._unsaved:
            self._unsaved = False
            self.config.update("overlay")

    def apply(self) -> None:
        cfg = self.config.section("overlay")
        self.hud.apply(cfg)
        self.popups.apply(cfg)
        self.sounds.set_volume(cfg["volume"])

    def close(self) -> None:
        self._save()
        self.hotkeys.stop()
        self.engine.bus.unsubscribe(self.channel)
        self.tray.hide()


def run_overlay(engine: Engine, config: Config, sounds: Path, profile_url: str) -> int:
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    overlay = Overlay(engine, config, sounds, profile_url)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    code = app.exec()
    overlay.close()
    return code
