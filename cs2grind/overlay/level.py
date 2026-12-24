"""Полоска уровня: появляется после раунда, когда опыт посчитан, и пока держишь Tab."""
from __future__ import annotations

import sys
import time
from typing import Callable

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter

from ..levels import MAX_LEVEL, position
from .reels import FACE, LIGHT, MUTED, tone
from .theme import MovableWindow, advance, font, ink_on, number, shape_path

WIDTH, HEIGHT = 640, 84
COUNT = 1.6  # секунд бежит полоска
TAB = 0x09
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def tab_state() -> Callable[[], bool]:
    """Только спрашиваем Windows, зажат ли Tab: ввод не перехватываем (см. keys.py)."""
    if sys.platform != "win32":
        return lambda: False
    import ctypes

    ask = ctypes.WinDLL("user32").GetAsyncKeyState
    ask.argtypes, ask.restype = (ctypes.c_int,), ctypes.c_short
    return lambda: bool(ask(TAB) & 0x8000)


class LevelWindow(MovableWindow):
    def __init__(self, read: Callable[[], tuple[dict, bool]], moved: Callable[[float, float], None]):
        """read -> (уровень из базы, идёт ли матч с раундами)."""
        super().__init__(moved)
        self._read, self._held_now = read, tab_state()
        self.allowed = self.in_game = self._held = False
        self._cfg: dict = {}
        self.accent = "#ffb224"
        self._view, self._rounds = read()
        self._from = self._to = float(self._view["xp"])  # уже посчитанный опыт
        self._since = self._until = -1e9
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._frame)
        self._hide = QTimer(self, singleShot=True)
        self._hide.timeout.connect(self._sync)
        self._keys = QTimer(self, interval=40)
        self._keys.timeout.connect(self._ask_tab)

    def apply(self, cfg: dict, movable: bool, smooth: bool, accent: str) -> None:
        self._cfg, self.accent = cfg, accent
        self._timer.setInterval(16 if smooth else 33)
        self.set_movable(movable)
        area = self.area or self.screen().geometry()
        scale = area.height() / 1080 * cfg["size"] / 100
        self.setFixedSize(round(WIDTH * scale), round(HEIGHT * scale))
        self.put(cfg["x"], cfg["y"])
        self._keys.start() if cfg["enabled"] and cfg["show_tab"] else self._keys.stop()
        self._sync()

    def allow(self, allowed: bool, in_game: bool) -> None:
        self.allowed, self.in_game = allowed, in_game
        self._sync()

    def round_over(self) -> None:
        """Раунд кончился: досчитываем то, что набрали."""
        self._load()
        if not self._cfg or not self._cfg["enabled"] or self._view["xp"] == self._to:
            return
        self._count()
        if self._cfg["show_round"]:
            self._until = time.monotonic() + self._cfg["seconds"]
        self._sync()

    def hold(self, held: bool) -> None:
        if held == self._held:
            return
        self._held = held
        if held:
            self._load()
            if not self._rounds and self._view["xp"] != self._to:  # в DM и мастерской раундов нет: считаем здесь
                self._count()
        self._sync()

    def _load(self) -> None:
        self._view, self._rounds = self._read()
        if self._view["xp"] < self._to:  # прогресс сбросили
            self._from = self._to = self._view["xp"]

    def _count(self) -> None:
        self._from, self._to, self._since = self._shown(), self._view["xp"], time.monotonic()

    def _shown(self) -> float:
        t = min(1.0, (time.monotonic() - self._since) / COUNT)
        return self._to - (self._to - self._from) * (1 - t) ** 3

    def _ask_tab(self) -> None:
        self.hold(self.allowed and self.in_game and self._held_now())

    def _sync(self) -> None:
        if not self._cfg:
            return
        now = time.monotonic()
        shown = self.allowed and self._cfg["enabled"] and (self._held or self.movable or now < self._until)
        if now < self._until:
            self._hide.start(round((self._until - now) * 1000) + 20)
        if shown and now - self._since < COUNT:
            self._timer.start()
        elif not shown:
            self._timer.stop()
        if self.isVisible() != shown:
            self.setVisible(shown)
            if shown:
                self.raise_()
        self.update()

    def _frame(self) -> None:
        if time.monotonic() - self._since >= COUNT:
            self._timer.stop()
        self.update()

    def paintEvent(self, _event) -> None:
        steps, xp = self._view["steps"], self._shown()
        if time.monotonic() - self._since < COUNT:
            xp = round(xp)  # дробные мелькали бы
        level, have, need = position(xp, steps)
        before = position(self._from, steps)[0]
        # После счёта ещё несколько секунд видно, сколько прибавилось.
        counted = time.monotonic() < self._until or time.monotonic() - self._since < COUNT
        gain = self._to - self._from if counted else 0
        waiting = self._view["xp"] - self._to  # набрано в этом раунде, посчитаем в конце
        accent = QColor(self.accent)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.width() / WIDTH, self.height() / HEIGHT)
        p.fillPath(shape_path(QRectF(0, 0, WIDTH, HEIGHT), "slanted", 16), tone("#0c0e13", 0.93))
        p.fillPath(shape_path(QRectF(0, 0, 112, HEIGHT), "slanted", 16), accent)
        text = str(level)
        size = 62 if len(text) < 3 else 50
        p.setFont(font(FACE, size))
        p.setPen(ink_on(accent))
        p.drawText(QRectF(0, 0, 100, HEIGHT), Qt.AlignmentFlag.AlignCenter, text)
        up = level > before and counted
        p.setFont(font(FACE, 27))
        p.setPen(accent if up else QColor(LIGHT))
        p.drawText(QRectF(128, 7, 330, 34), LEFT, "Новый уровень" if up else "Максимальный уровень" if level >= MAX_LEVEL else f"До {level + 1} уровня {number(max(0.1, round(need - have, 1)))} XP")
        note = f"+{number(gain)} XP" if gain > 0 else f"+{number(waiting)} за раунд" if waiting > 0 else ""
        if note:
            p.setFont(font(FACE, 27))
            p.setPen(accent)
            p.drawText(QRectF(300, 7, WIDTH - 322, 34), RIGHT, note)
        bar = QRectF(128, 46, WIDTH - 164, 13)
        p.fillRect(bar, tone("#ffffff", 0.14))
        share = min(1.0, have / need)
        if waiting > 0:
            p.fillRect(QRectF(bar.left(), bar.top(), bar.width() * min(1.0, (have + waiting) / need), bar.height()), tone(self.accent, 0.4))
        p.fillRect(QRectF(bar.left(), bar.top(), bar.width() * share, bar.height()), accent)
        old = position(self._from, steps)[1] / need if level == before else 0
        if counted and share > old:  # светлый кусок: то, что прибавилось сейчас
            p.fillRect(QRectF(bar.left() + bar.width() * old, bar.top(), bar.width() * (share - old), bar.height()), tone("#ffffff", 0.45))
        for i in range(1, 10):
            p.fillRect(QRectF(bar.left() + bar.width() * i / 10 - 1, bar.top(), 2, bar.height()), tone("#0c0e13", 0.8))
        small = f"{number(have)} / {number(need)}"
        p.setFont(font(FACE, 17))
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(128, 61, advance(FACE, 17, small) + 6, 20), LEFT, small)
        if self._view["boost"]:
            p.drawText(QRectF(300, 61, WIDTH - 336, 20), RIGHT, f"заработок +{self._view['boost']}%")
        p.end()
