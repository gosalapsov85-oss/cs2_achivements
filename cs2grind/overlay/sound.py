from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QObject, QUrl

try:
    from PyQt6.QtMultimedia import QSoundEffect
except ImportError as exc:  # без аудиобиблиотек оверлей работает молча
    QSoundEffect = None
    logging.getLogger(__name__).warning("Звук недоступен: %s", exc)

TIERS = {"bronze", "silver", "gold", "platinum", "diamond"}


class Sounds(QObject):
    def __init__(self, folder: Path, parent: QObject | None = None):
        super().__init__(parent)
        self._effects = {}
        self._muted = False
        if QSoundEffect is None:
            return
        for path in folder.glob("*.wav"):
            effect = QSoundEffect(self)
            effect.setSource(QUrl.fromLocalFile(str(path)))
            self._effects[path.stem] = effect

    def set_volume(self, volume: float) -> None:
        self._muted = volume <= 0
        for effect in self._effects.values():
            effect.setVolume(volume)

    def play(self, name: str) -> None:
        if self._muted:
            return
        if effect := self._effects.get("tier" if name in TIERS else name):
            effect.play()
