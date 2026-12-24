from __future__ import annotations

import logging
import random
from pathlib import Path

from PyQt6.QtCore import QObject, QUrl

try:
    from PyQt6.QtMultimedia import QSoundEffect
except ImportError as exc:  # без аудиобиблиотек оверлей работает молча
    QSoundEffect = None
    logging.getLogger(__name__).warning("Звук недоступен: %s", exc)

from ..sounds import Library

TIERS = {"bronze", "silver", "gold", "platinum", "diamond"}


class Sounds(QObject):
    """Держит открытыми только выбранные звуки: файл с диска в момент убийства запоздал бы."""

    def __init__(self, library: Library, parent: QObject | None = None):
        super().__init__(parent)
        self._library = library
        self._chosen: dict[str, tuple[list[Path], float]] = {}
        self._effects: dict[Path, QSoundEffect] = {}
        self._volume = 0.0

    def configure(self, volume: float, chosen: dict[str, dict]) -> None:
        self._volume = volume
        self._chosen = {action: (self._library.paths(item["file"]), item["volume"] / 100) for action, item in chosen.items()}
        if QSoundEffect is None or not volume:
            return
        wanted = {path for paths, _ in self._chosen.values() for path in paths}
        for path in set(self._effects) - wanted:
            self._effects.pop(path).deleteLater()
        for path in wanted - set(self._effects):
            effect = self._effects[path] = QSoundEffect(self)
            effect.setSource(QUrl.fromLocalFile(str(path)))

    def play(self, action: str) -> None:
        paths, gain = self._chosen.get("tier" if action in TIERS else action, ([], 0))
        if not paths or not self._volume:
            return
        if effect := self._effects.get(random.choice(paths)):
            effect.setVolume(min(1.0, self._volume * gain))
            effect.play()
