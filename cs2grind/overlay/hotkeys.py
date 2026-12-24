from __future__ import annotations

import logging

from PyQt6.QtCore import QObject, pyqtSignal

log = logging.getLogger(__name__)


class Hotkeys(QObject):
    """Слушает клавиши в потоке pynput и передаёт их в поток Qt через сигнал."""

    pressed = pyqtSignal(str)

    def __init__(self, bindings: dict[str, str], parent: QObject | None = None):
        super().__init__(parent)
        self._listener = None
        self._bindings: dict[str, str] = {}
        self.bind(bindings)

    def bind(self, bindings: dict[str, str]) -> None:
        """Клавиши можно менять в меню без перезапуска."""
        if bindings == self._bindings:
            return
        self.stop()
        self._bindings = dict(bindings)
        try:
            from pynput import keyboard

            self._listener = keyboard.GlobalHotKeys({
                self._combo(key): (lambda name=action: self.pressed.emit(name))
                for action, key in bindings.items() if key
            })
            self._listener.start()
        except Exception as exc:  # неверная клавиша в config.json или нет доступа к вводу
            log.error("Горячие клавиши не работают: %s. Используйте меню в трее.", exc)

    @staticmethod
    def _combo(key: str) -> str:
        """"Ctrl+F9" -> "<ctrl>+<f9>" (формат pynput)."""
        parts = [part.strip().lower() for part in key.split("+")]
        return "+".join(part if len(part) == 1 else f"<{part.strip('<>')}>" for part in parts)

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
            self._listener = None
