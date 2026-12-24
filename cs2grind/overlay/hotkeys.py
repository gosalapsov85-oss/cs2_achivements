from __future__ import annotations

import logging
import sys

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal

from ..keys import KeyWatch

log = logging.getLogger(__name__)


class Hotkeys(QObject):
    """В Windows опрашивает клавиши таймером, ввод не перехватывает (см. keys.py). В других системах слушает pynput."""

    pressed = pyqtSignal(str)

    def __init__(self, bindings: dict[str, str], parent: QObject | None = None):
        super().__init__(parent)
        self._listener = self._watch = self._state = None
        self._timer = QTimer(self, interval=15)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._poll)
        if sys.platform == "win32":
            import ctypes

            self._state = ctypes.WinDLL("user32").GetAsyncKeyState
            self._state.argtypes, self._state.restype = (ctypes.c_int,), ctypes.c_short
        self._bindings: dict[str, str] = {}
        self.bind(bindings)

    def bind(self, bindings: dict[str, str]) -> None:
        """Клавиши можно менять в меню без перезапуска."""
        if bindings == self._bindings:
            return
        self.stop()
        self._bindings = dict(bindings)
        try:
            if self._state:
                self._watch = KeyWatch(bindings, self._state)
                self._timer.start()
                return
            from pynput import keyboard

            self._listener = keyboard.GlobalHotKeys({
                self._combo(key): (lambda name=action: self.pressed.emit(name))
                for action, key in bindings.items() if key
            })
            self._listener.start()
        except Exception as exc:  # неверная клавиша в config.json или нет доступа к вводу
            log.error("Горячие клавиши не работают: %s. Используйте меню в трее.", exc)

    def _poll(self) -> None:
        for name in self._watch.poll():
            self.pressed.emit(name)

    @staticmethod
    def _combo(key: str) -> str:
        """"Ctrl+F9" -> "<ctrl>+<f9>" (формат pynput)."""
        parts = [part.strip().lower() for part in key.split("+")]
        return "+".join(part if len(part) == 1 else f"<{part.strip('<>')}>" for part in parts)

    def stop(self) -> None:
        self._timer.stop()
        if self._listener:
            self._listener.stop()
            self._listener = None
