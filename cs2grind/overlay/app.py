"""Связывает очередь движка с окнами. Все виджеты живут в главном потоке."""
from __future__ import annotations

import queue
import signal
import sys
import time
from typing import Callable

from PyQt6.QtCore import QObject, QPoint, QRectF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ..config import Config
from ..engine import Engine
from ..preview import Previewer
from ..sounds import Library
from .blocks import SceneLayer
from .chance import ChanceWindow
from .game import GameWindow
from .hotkeys import Hotkeys
from .hud import Hud
from .menu import Menu, open_menu
from .popups import Popups
from .level import LevelWindow
from .reels import AuctionWindow, DialWindow, WheelWindow
from .samples import render
from .sound import Sounds
from .theme import icon, load_fonts, shape_path


class Overlay(QObject):
    preview_asked = pyqtSignal()

    def __init__(self, engine: Engine, config: Config, sounds: Library, profile_url: str, previewer: Previewer | None = None,
                 actions: dict[str, Callable[[], None]] | None = None, views: dict[str, Callable[[], dict]] | None = None):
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
        self.actions, self.views = actions or {}, views or {}  # апгрейд, колесо и ставка по клавише
        self.wheel, self.bonus, self.dial = WheelWindow(self.sounds.play, self._on_wheel_moved), WheelWindow(self.sounds.play), DialWindow(self.sounds.play, self._on_dial_moved)
        self.auction = AuctionWindow(self._on_auction_moved)
        self.chance = ChanceWindow(self._on_chance_moved)
        self.level = LevelWindow(lambda: (engine.rules.levels.view(), engine.rules.mode.kind == "match"), self._on_level_moved)
        self.scene = SceneLayer(self.views.get("scene"), self)
        for reel in (self.wheel, self.bonus, self.dial):
            reel.done = self._spin_done
        self.bonus.slides = True
        self.dial.seen = self.bonus.seen = self._clear_auction
        self._chance_view: dict | None = None  # настоящий матч, пока на экране проба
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
        self._coin = ""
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
            if event["type"] in ("quick", "fun_spin", "bonus_spin", "fun", "fun_time"):
                self._on_reel(event)
                continue  # баланс не обновляем: он выдал бы исход до конца прокрутки
            if event["type"] == "scene":
                self.scene.refresh()
                continue
            if event["type"] == "chance":
                self._on_chance(event)
                continue
            if event["type"] == "connect":
                if self._menu_open():
                    self.menu_window.leave()
                QDesktopServices.openUrl(QUrl(event["url"]))
                continue
            if event["type"] == "xp":
                self.level.round_over()
                continue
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
        if self._coin:  # убийство и хедшот приходят вместе, звук на них один
            self.sounds.play(self._coin)
            self._coin = ""
        if dirty:
            self.hud.set_state(self.engine.snapshot())

    def _on_reel(self, event: dict) -> None:
        if event["type"] == "fun":
            self._show_auction()
        elif event["type"] == "fun_time":
            if self._shown():
                self.sounds.play("time")
        else:
            self._show_reels()
            {"quick": self.dial, "fun_spin": self.wheel, "bonus_spin": self.bonus}[event["type"]].push(event["spin"])

    def _on_chance(self, event: dict) -> None:
        demo = bool(event.get("demo"))
        if demo:  # проба из меню: поверх него и без матча
            self._demo.start()
            QTimer.singleShot(6500, self._end_chance_demo)
            self._show_windows()
        else:
            self._chance_view = event["view"]
        self.chance.show_view(event["view"], demo)
        if self.chance.isVisible():
            self.chance.raise_()

    def _end_chance_demo(self) -> None:
        """Вернуть на экран настоящий матч, если во время пробы он не сменился."""
        if self.chance.sample:
            self.chance.show_view({**self._chance_view, "before": None} if self._chance_view else None)

    def _on_wheel_moved(self, x: float, y: float) -> None:
        self.config.update("fun", place="custom", x=x, y=y)
        self.wheel.fun = self.config.section("fun")

    def _on_dial_moved(self, x: float, y: float) -> None:
        self.config.update("quick", place="custom", x=x, y=y)
        self.dial.quick = self.bonus.dock = self.config.section("quick")

    def _clear_auction(self) -> None:
        busy = next((reel for reel in (self.dial, self.bonus) if reel.isVisible() and not reel.big), None)
        self.auction.give_way(busy.geometry() if busy else None)

    def _on_level_moved(self, x: float, y: float) -> None:
        self.config.update("levels", x=x, y=y)

    def _on_auction_moved(self, x: float, y: float) -> None:
        self.config.update("fun", panel_place="custom", panel_x=x, panel_y=y)
        self._show_auction()

    def _on_chance_moved(self, x: float, y: float) -> None:
        self.config.update("chance", place="custom", x=x, y=y)

    def _show_event(self, event: dict) -> None:
        kind = event["type"]
        if kind == "credit":
            self.hud.add_credit(event["amount"], event["reason"])
            if event["amount"] > 0:
                self._coin = "headshot" if event["reason"].startswith("Хедшот") else self._coin or "credit"
        elif kind == "notice":
            self.popups.push({"style": "mission", "icon": event["icon"], "title": event["title"], "reward": 0,
                              "label": event["label"], "description": "", "sound": "notice"})
        elif kind == "ban":
            minutes = event["minutes"]
            self.popups.push({
                "style": "mission", "icon": "time-bomb", "title": f"Пауза {minutes} мин" if minutes else "Пора перезайти", "reward": 0,
                "label": "Похоже на накрутку" if minutes else "Дальше не считаем", "description": event["reason"], "sound": "notice",
            })
        elif kind == "level":
            card, boost = event["card"], f"Заработок теперь +{event['boost']}%" if event["boost"] else ""
            self.popups.push({
                "style": card["rarity_style"] if card else "mission", "icon": "laurels-trophy", "title": f"Уровень {event['level']}", "reward": event["reward"], "label": boost or "Новый уровень",
                "description": f"Карточка: {card['name']} «{card['finish_name']}»" if card else "Кредиты уже на балансе", "sound": "tier",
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
        self._show_auction()
        cfg = self.config.section("overlay")
        if cfg["position"] == "custom" and self._position != "custom":  # панель остаётся там, где стояла
            self.change({"x": self.hud.x(), "y": self.hud.y()})
        else:
            self.apply()

    def _raise(self) -> None:
        if self._menu_open():
            return  # не перекрываем меню
        for window in (*self.scene.windows.values(), self.auction, self.hud, self.wheel, self.bonus, self.dial, self.chance, self.level, self.popups):
            if window.isVisible():
                window.raise_()

    # ---------- действия ----------
    def _on_hotkey(self, name: str) -> None:
        {
            "toggle_overlay": self.toggle_overlay, "settings": self.toggle_menu,
            "click_through": self.toggle_click_through,
        }.get(name, lambda: self._play(name))()

    def _play(self, name: str) -> None:
        """Клавиша слышна во всей Windows: если игра свёрнута, ставку не делаем."""
        if name in self.actions and (self.game.active or self._menu_open() or not self.game.found):
            self.actions[name]()

    def _spin_done(self) -> None:
        """Докрутилось: теперь баланс и таблица могут показать итог."""
        self.hud.set_state(self.engine.snapshot())
        self._show_auction()

    def _show_auction(self) -> None:
        view = self.views["fun"]() if "fun" in self.views and self.config.section("fun")["panel"] else None
        spin = view and view["spin"]
        if spin and time.time() < spin["started"] + spin["seconds"]:
            return  # не выдаём, кто вылетел: таблицу обновит _spin_done
        self.auction.show_view(view)

    def _show_reels(self) -> None:
        shown = self._shown()
        # Колесо в открытом меню и так видно, а апгрейд и бесплатный прокрут показываем и поверх меню.
        over = shown or self._menu_open()
        for reel in (self.dial, self.bonus):
            reel.enlarge(self._menu_open())
        self.dial.allow(over)
        self.bonus.allow(over)
        self.wheel.allow(shown)
        self.auction.allow(shown)
        self.chance.allow(shown)
        self.level.allow(shown, self.game.active)
        self.scene.allow(shown)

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
        self._show_reels()

    def _on_game(self) -> None:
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
            self.menu_window = open_menu(f"{self.profile_url}/?menu=1#cases", self.actions.get("connect", lambda _text: None))
            if not self.menu_window:
                self.open_browser()
                return
            self.menu_window.closed.connect(self._on_menu_closed)
            self.menu_window.crashed.connect(self._on_menu_crashed)
        self.menu_window.accent = self.config.section("look")["hud"]["accent"]
        self.menu_window.open(self.game.area)
        self._show_windows()
        self._take_mouse(8)

    def _take_mouse(self, tries: int) -> None:
        """Пока активна CS2, мышь крутит камеру. Делаем активным меню и проверяем, что Windows послушалась."""
        if self._menu_open() and not self.game.take_focus(int(self.menu_window.winId())) and tries:
            QTimer.singleShot(40, lambda: self._take_mouse(tries - 1))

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
        for window in (self.hud, self.popups, self.wheel, self.bonus, self.dial, self.auction, self.chance, self.level):
            window.area = self.game.area
        fun = self.config.section("fun")
        self.wheel.apply(fun, self.hud.movable)
        quick = self.config.section("quick")
        self.dial.apply(quick, self.hud.movable)
        self.bonus.dock = quick
        self.bonus.apply(fun, False)
        self.auction.set_movable(self.hud.movable)
        self.scene.apply(self.game.area, self.hud.movable)
        for reel in (self.wheel, self.bonus, self.dial):
            reel.configure(self.config.section("stage"))
        stage = self.config.section("stage")
        self.chance.apply(self.config.section("chance"), self.hud.movable, stage["smooth"] and not stage["light"])
        self.level.apply(self.config.section("levels"), self.hud.movable, stage["smooth"] and not stage["light"], look["hud"]["accent"])
        self.hud.apply(cfg, look["hud"])
        self.popups.apply(cfg, look["cards"])
        self.sounds.configure(cfg["volume"] if cfg["sound"] else 0, self.config.section("sounds"))
        self._show_windows()

    def close(self) -> None:
        if self.menu_window:
            self.menu_window.shutdown()
            self.menu_window = None
        for reel in (self.wheel, self.bonus, self.dial):
            reel.reset()
        self.scene.close()
        self._save()
        self.hotkeys.stop()
        self.engine.bus.unsubscribe(self.channel)
        self.tray.hide()


def run_overlay(engine: Engine, config: Config, sounds: Library, profile_url: str, previewer: Previewer,
                actions: dict[str, Callable[[], None]], views: dict[str, Callable[[], dict]]) -> int:
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    overlay = Overlay(engine, config, sounds, profile_url, previewer, actions, views)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    code = app.exec()
    overlay.close()
    return code
