"""Связывает очередь движка с окнами. Все виджеты живут в главном потоке."""
from __future__ import annotations

import queue
import signal
import sys
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QObject, QPoint, QRectF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ..config import Config
from ..engine import Engine
from ..preview import Previewer
from .game import GameWindow
from .hotkeys import Hotkeys
from .hud import Hud
from .menu import Menu, Stage, open_menu, open_stage
from .popups import Popups
from .samples import render
from .sound import Sounds
from .theme import icon, load_fonts, shape_path


class Overlay(QObject):
    preview_asked = pyqtSignal()

    def __init__(self, engine: Engine, config: Config, sounds: Path, profile_url: str, previewer: Previewer | None = None,
                 actions: dict[str, Callable[[], None]] | None = None):
        super().__init__()
        self.engine, self.config, self.profile_url = engine, config, profile_url
        load_fonts()
        cfg = config.section("overlay")
        self.sounds = Sounds(sounds, self)
        self.game = GameWindow(self)
        self.game.changed.connect(self._on_game)
        self.hud = Hud(cfg["click_through"])
        self.popups = Popups()
        self.popups.on_show = self.sounds.play
        self.hud.dragged.connect(self._on_dragged)
        self.menu_window: Menu | None = None
        self.stage: Stage | None = None
        self.actions = actions or {}  # апгрейд и колесо по клавише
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
        self._demo = QTimer(self, interval=6500, singleShot=True)  # проба из «Вида» видна и поверх меню
        self._demo.timeout.connect(self._show_windows)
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
        self._show_windows()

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
            if event["type"] in ("quick", "fun_spin", "fun", "fun_time"):
                if event["type"] != "fun" or self.config.section("fun")["panel"]:
                    self._need_stage()
                continue  # баланс не обновляем: он выдал бы исход до конца прокрутки
            if event["type"] == "config":
                self._on_config()
            elif event.get("demo"):
                self._demo.start()
                self._show_windows()
                self._show_event(event)
                self.hud.raise_()
                self.popups.raise_()
            elif self._shown():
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
        elif kind == "notice":
            self.popups.push({"style": "mission", "icon": event["icon"], "title": event["title"], "reward": 0,
                              "label": event["label"], "description": "", "sound": "mission"})
        elif kind == "ban":
            minutes = event["minutes"]
            self.popups.push({
                "style": "mission", "icon": "time-bomb", "title": f"Пауза {minutes} мин" if minutes else "Пора перезайти", "reward": 0,
                "label": "Похоже на накрутку" if minutes else "Дальше не считаем", "description": event["reason"], "sound": "mission",
            })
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
        self.hotkeys.bind(self.config.section("hotkeys"))
        if self.config.section("fun")["panel"]:
            self._need_stage()
        cfg = self.config.section("overlay")
        if cfg["position"] == "custom" and self._position != "custom":  # панель остаётся там, где стояла
            self.change({"x": self.hud.x(), "y": self.hud.y()})
        else:
            self.apply()

    def _raise(self) -> None:
        if self._menu_open():
            return  # не перекрываем меню
        for window in (self.stage, self.hud, self.popups):
            if window and window.isVisible():
                window.raise_()

    # ---------- действия ----------
    def _on_hotkey(self, name: str) -> None:
        {
            "toggle_overlay": self.toggle_overlay, "settings": self.toggle_menu,
            "click_through": self.toggle_click_through,
            "upgrade": lambda: self._play("upgrade"), "wheel": lambda: self._play("wheel"),
        }.get(name, lambda: None)()

    def _play(self, name: str) -> None:
        """Клавиша слышна во всей Windows: если игра свёрнута, ставку не делаем."""
        if name in self.actions and (self.game.active or self._menu_open() or not self.game.found):
            self._need_stage()
            self.actions[name]()

    def _need_stage(self) -> None:
        if not self.stage and (stage := open_stage(f"{self.profile_url}/stage?game=1")):
            self.stage = stage
            stage.wanted.connect(lambda _: self._show_stage())

    def _show_stage(self) -> None:
        if not self.stage:
            return
        want = self.stage.want
        # Колесо в открытом меню и так видно, а апгрейд по клавише показываем и поверх меню.
        shown = bool(want) and (self._shown() or (want == "quick" and self._menu_open()))
        if shown:
            self.stage.cover(self.game.area)
        if self.stage.isVisible() != shown:
            self.stage.setVisible(shown)
            if shown:
                self.stage.raise_()

    def toggle_overlay(self) -> None:
        self.visible = not self.visible
        self._show_windows()

    def _menu_open(self) -> bool:
        return bool(self.menu_window and self.menu_window.isVisible())

    def _shown(self) -> bool:
        """Панель живёт в игре: свернули CS2 или открыли меню — панели нет."""
        if self._demo.isActive():
            return True
        if not self.visible or self._menu_open():
            return False
        # Окно игры не нашлось — показываем, иначе панель было бы не настроить без CS2.
        only = self.config.section("overlay")["only_game"] and self.game.found and not self.hud.movable
        return self.game.active or not only

    def _show_windows(self) -> None:
        shown = self._shown()
        if self.hud.isVisible() != shown:
            self.hud.setVisible(shown)
        if not shown:
            self.popups.clear()
        self._show_stage()

    def _on_game(self) -> None:
        if self.game.found:  # страница загружается заранее, чтобы первая прокрутка началась сразу
            self._need_stage()
        if not self._menu_open():
            self.apply()

    def toggle_click_through(self) -> None:
        self.change({"click_through": not self.config.section("overlay")["click_through"]})

    def open_browser(self) -> None:
        QDesktopServices.openUrl(QUrl(self.profile_url))

    def toggle_menu(self) -> None:
        if self._menu_open():
            self.menu_window.leave()
            return
        if not self.menu_window:
            self.menu_window = open_menu(f"{self.profile_url}/?menu=1#cases")
            if not self.menu_window:
                self.open_browser()
                return
            self.menu_window.closed.connect(self._on_menu_closed)
            self.menu_window.crashed.connect(self._on_menu_crashed)
        self.menu_window.open(self.game.area)
        self._show_windows()

    def _on_menu_closed(self) -> None:
        self.apply()
        self.hud.set_state(self.engine.snapshot())
        self.game.focus()

    def _on_menu_crashed(self) -> None:
        """Процесс страницы упал: в следующий раз откроем новую."""
        window, self.menu_window = self.menu_window, None
        if window:
            window.hide()
            window.deleteLater()
        self.apply()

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
        self.hud.area = self.popups.area = self.game.area
        self.hud.apply(cfg, look["hud"])
        self.popups.apply(cfg, look["cards"])
        self.sounds.set_volume(cfg["volume"] if cfg["sound"] else 0)
        self._show_windows()

    def close(self) -> None:
        for window in (self.menu_window, self.stage):
            if window:
                window.shutdown()
        self.menu_window = self.stage = None
        self._save()
        self.hotkeys.stop()
        self.engine.bus.unsubscribe(self.channel)
        self.tray.hide()


def run_overlay(engine: Engine, config: Config, sounds: Path, profile_url: str, previewer: Previewer,
                actions: dict[str, Callable[[], None]]) -> int:
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    overlay = Overlay(engine, config, sounds, profile_url, previewer, actions)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    code = app.exec()
    overlay.close()
    return code
