"""Какой звук на какое действие. Сами файлы лежат в sounds/ (CC0), свои — в папке с прогрессом."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .storage import Store

# действие: (группа, название, звук по умолчанию, громкость в процентах)
ACTIONS = {
    "credit": ("В игре", "Начислили за убийство", "chip", 80),
    "headshot": ("В игре", "Хедшот", "dink", 90),
    "mission": ("В игре", "Новое задание", "handbell2", 70),
    "mission_done": ("В игре", "Задание выполнено", "steel5", 100),
    "notice": ("В игре", "Сообщение", "ting2", 70),
    "tier": ("Достижения", "Новый уровень", "bell1", 100),
    "common": ("Достижения", "Обычное", "gem4", 90),
    "rare": ("Достижения", "Редкое", "ting1", 100),
    "epic": ("Достижения", "Эпическое", "hit5", 100),
    "legendary": ("Достижения", "Легендарное", "steel4", 100),
    "mythic": ("Достижения", "Мифическое", "fanfare", 100),
    "case": ("Азартное", "Открыли кейс", "crate", 100),
    "spin": ("Азартное", "Колесо или стрелка пошли", "swish", 90),
    "tick": ("Азартное", "Тик прокрутки", "tick", 55),
    "land": ("Азартное", "Остановилось", "latch", 90),
    "win": ("Азартное", "Выигрыш", "purse", 100),
    "jackpot": ("Азартное", "Занос", "coinshake2", 100),
    "lose": ("Азартное", "Мимо", "body", 80),
    "heart": ("Азартное", "Напряжение перед концом", "drum1", 70),
    "buy": ("Азартное", "Покупка в магазине", "chipstack", 100),
    "arm": ("Бомба C4", "Взвели", "say_planted", 90),
    "press": ("Бомба C4", "Нажали кнопку", "button", 80),
    "safe": ("Бомба C4", "Чисто", "switch", 100),
    "beep": ("Бомба C4", "Тиканье", "glass", 50),
    "defuse": ("Бомба C4", "Забрали выигрыш", "say_defused", 100),
    "boom": ("Бомба C4", "Взрыв", "rocket", 100),
    "time": ("Стрим", "Аукцион: время вышло", "gong1", 100),
    "click": ("Меню", "Щелчок по кнопкам меню", "", 40),
}
DEFAULTS = {key: {"file": file, "volume": volume} for key, (_, _, file, volume) in ACTIONS.items()}

# Готовые наборы: отличия от набора «Казино», который стоит по умолчанию.
SETS = {
    "casino": ("Казино", "Фишки, монеты и сукно", {}),
    "armory": ("Оружейка", "Затворы, ножи, железо", {
        "credit": "bolt", "headshot": "anvil", "mission": "draw", "mission_done": "unsheath1", "tier": "sword", "common": "bolt", "rare": "draw",
        "epic": "slice", "legendary": "cannon2", "mythic": "thunder", "case": "lock", "spin": "chain3", "tick": "switch", "land": "plate",
        "win": "shells", "jackpot": "cannon1", "lose": "tin", "heart": "drum2", "buy": "latch", "defuse": "unsheath2", "time": "gong2",
    }),
    "band": ("Оркестр", "Живые инструменты", {
        "credit": "pizzi1", "headshot": "hit4", "mission": "pizzi4", "mission_done": "pizzi5", "tier": "steel1", "common": "pizzi8", "rare": "steel3",
        "epic": "sax4", "legendary": "steel4", "mythic": "fanfare", "case": "timpani", "spin": "drum1", "land": "hit1", "win": "steel2",
        "jackpot": "fanfare", "lose": "sax3", "heart": "timpani", "buy": "hit6", "defuse": "steel6", "time": "gong1",
    }),
    "jazz": ("Саксофон", "Всё под саксофон", {
        "credit": "sax1", "headshot": "sax8", "mission": "sax3", "mission_done": "sax2", "tier": "sax5", "common": "sax1", "rare": "sax7", "epic": "sax6",
        "legendary": "sax4", "mythic": "sax4", "land": "hit1", "win": "sax2", "jackpot": "sax4", "lose": "sax3", "defuse": "sax6",
    }),
    "caster": ("Комментатор", "Живые голоса на английском", {
        "mission_done": "say_done", "tier": "say_level", "epic": "say_combo", "legendary": "say_congrats", "mythic": "say_flawless", "win": "say_win",
        "jackpot": "say_yeehaa", "lose": "say_lose", "boom": "rocket", "time": "say_over", "arm": "say_fire",
    }),
    "table": ("Карточный стол", "Карты, кости и дерево", {
        "credit": "card1", "headshot": "dice1", "mission": "pack1", "mission_done": "fan1", "tier": "shuffle", "rare": "pack2", "epic": "fan2",
        "legendary": "coinshake2", "mythic": "coinshake1", "case": "pack1", "spin": "dieshake1", "tick": "tap", "land": "dice2", "win": "chiphand2",
        "lose": "cardslide2", "buy": "card3", "arm": "pack2", "defuse": "chipstack2",
    }),
    "soft": ("Тихий", "Короткие и негромкие", {
        "credit": "tick1", "headshot": "glass1", "mission": "ting3", "mission_done": "ting2", "tier": "ting1", "epic": "bowl1", "legendary": "bowl2",
        "mythic": "bell2", "spin": "", "tick": "click3", "land": "click1", "win": "chips", "jackpot": "purse4", "lose": "", "heart": "", "arm": "button2",
        "beep": "", "defuse": "ting1", "boom": "body1",
    }),
}
MAX_OWN, MAX_BYTES = 100, 4 * 1024 * 1024


class SoundError(ValueError):
    pass


class Library:
    def __init__(self, folder: Path, store: Store, own: Path | None = None):
        self.folder, self.own, self._store = folder, own, store
        self.groups = json.loads((folder / "sounds.json").read_text(encoding="utf-8"))
        self._files = {}
        for group in self.groups:
            for item in group["items"]:
                self._files[item["id"]] = item["files"]
                self._files.update({file: [file] for file in item["files"]})

    def _mine(self) -> dict[str, str]:
        return self._store.board("sounds") or {}

    def knows(self, sound: str) -> bool:
        return sound == "" or sound in self._files or sound in self._mine()

    def path(self, file: str) -> Path | None:
        if self._files.get(file) == [file]:
            return self.folder / f"{file}.wav"
        return self.own / f"{file}.wav" if self.own and file in self._mine() else None

    def paths(self, sound: str) -> list[Path]:
        """Несколько файлов у одного звука играют вперемешку: одинаковый щелчок сто раз подряд режет слух."""
        return [path for file in self._files.get(sound, [sound]) if (path := self.path(file)) and path.exists()]

    def add(self, name: str, raw: bytes) -> str:
        name = " ".join(str(name).split())[:40] or "Свой звук"
        if not self.own or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE" or len(raw) > MAX_BYTES:
            raise SoundError("Не получилось прочитать звук. Подойдёт файл до 20 секунд")
        mine = self._mine()
        key = "own_" + hashlib.sha256(raw).hexdigest()[:12]
        if len(mine) >= MAX_OWN and key not in mine:
            raise SoundError(f"Своих звуков может быть не больше {MAX_OWN}")
        self.own.mkdir(parents=True, exist_ok=True)
        (self.own / f"{key}.wav").write_bytes(raw)
        with self._store.transaction():
            self._store.save_board("sounds", {**mine, key: name})
        return key

    def remove(self, key: str) -> None:
        mine = self._mine()
        if mine.pop(key, None) is None or not self.own:
            raise SoundError("Такого звука нет")
        with self._store.transaction():
            self._store.save_board("sounds", mine)
        (self.own / f"{key}.wav").unlink(missing_ok=True)

    def view(self) -> dict:
        return {
            "groups": self.groups, "own": [{"id": key, "name": name, "files": [key]} for key, name in self._mine().items()],
            "actions": [{"id": key, "group": group, "title": title} for key, (group, title, _, _) in ACTIONS.items()],
            "sets": [{"id": key, "name": name, "note": note} for key, (name, note, _) in SETS.items()],
        }


def collection(name: str) -> dict[str, dict]:
    if name not in SETS:
        raise SoundError("Такого набора нет")
    changes = SETS[name][2]
    return {key: {"file": changes.get(key, item["file"]), "volume": item["volume"]} for key, item in DEFAULTS.items()}
