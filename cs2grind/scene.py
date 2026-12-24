"""Мастерская экрана: блоки поверх игры, их место, вид и живые данные.

Рисует блоки overlay/blocks.py, здесь только что показывать. Раскладка лежит в таблице boards,
поэтому сброс прогресса её не трогает.
"""
from __future__ import annotations

import base64
import binascii
import copy
import hashlib
import math
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .events import WEAPONS, Death, Fact, Kill, MatchLoss, MatchMode, MatchWin, RoundEnd, RoundStart
from .look import FONTS, SHAPES
from .storage import Store

MAX_BLOCKS, MAX_SAVED, MAX_IMAGE, MAX_FILE = 40, 30, 8 * 1024 * 1024, 30 * 1024 * 1024
LOST = "Прошлая сцена"
ROUND_SECONDS = 8  # сколько блок «после раунда» остаётся на экране
COLOR = re.compile(r"#[0-9a-f]{6}", re.I)
FILE = re.compile(r"[0-9a-f]{16}\.(png|jpg|webp|gif)")


class SceneError(ValueError):
    pass


def _choice(key, label, default, options):
    return {"key": key, "label": label, "kind": "choice", "default": default, "options": options}


def _number(key, label, default, low, high, step=1):
    return {"key": key, "label": label, "kind": "number", "default": default, "min": low, "max": high, "step": step}


def _text(key, label, default, size=60):
    return {"key": key, "label": label, "kind": "text", "default": default, "max": size}


def _toggle(key, label, default):
    return {"key": key, "label": label, "kind": "toggle", "default": default}


def _color(key, label, default):
    return {"key": key, "label": label, "kind": "color", "default": default}


WHEN = {"always": "Всегда", "match": "Только в матче", "round": "Несколько секунд после раунда", "last": "Когда из наших жив один (1vX)"}
COMMON = [
    _number("size", "Размер, %", 100, 30, 400, 5), _number("opacity", "Прозрачность, %", 100, 10, 100, 5),
    _choice("when", "Когда показывать", "always", WHEN),
    _color("color", "Главный цвет", "#ffb224"), _color("enemy", "Цвет врагов", "#ff5a52"), _color("ink", "Цвет текста", "#f6f4ee"),
    _number("back", "Подложка, %", 90, 0, 100, 5), _choice("shape", "Форма подложки", "slanted", SHAPES),
    _choice("font", "Шрифт", "narrow", FONTS), _toggle("pulse", "Вспышка при изменении", True),
]
TYPES: dict[str, dict] = {
    "series": {"title": "Серия BO3, BO5", "options": [
        _choice("best", "Формат", 3, {1: "BO1", 3: "BO3", 5: "BO5", 7: "BO7"}),
        _choice("style", "Вид", "dots", {"dots": "Кружки", "diamonds": "Ромбы", "bars": "Полоски", "score": "Цифры"}),
        _text("us_name", "Мы", "Мы", 24), _text("them_name", "Они", "Они", 24), _toggle("auto", "Засчитывать матчи самому", True)]},
    "alive": {"title": "Сколько в сколько", "options": [
        _choice("style", "Вид", "numbers", {"numbers": "Цифры", "people": "Человечки", "bars": "Блоки"}),
        _toggle("auto", "Учитывать мои киллы и смерть", True)]},
    "score": {"title": "Счёт и раунды", "options": [_toggle("history", "История раундов", True), _number("rounds", "Сколько раундов видно", 12, 3, 24)]},
    "challenge": {"title": "Челлендж", "options": [
        _text("title", "Задание", "Только Deagle"), _choice("weapon", "Оружие", "deagle", {"": "Любое", **WEAPONS}),
        _toggle("headshot", "Только в голову", False), _number("target", "Сколько киллов", 10, 1, 10000)]},
    "streak": {"title": "Стрик", "options": [_text("title", "Подпись", "Стрик", 24), _number("hot", "Загорается с", 5, 2, 100)]},
    "bet": {"title": "Ставка на раунд", "options": []},
    "counter": {"title": "Счётчик", "options": [_text("title", "Подпись", "Смерти от Саши", 40), _toggle("key", "Менять клавишей", True)]},
    "timer": {"title": "Таймер", "options": [_text("title", "Подпись", "До конца", 40), _number("minutes", "Минут", 10, 1, 600)]},
    "text": {"title": "Текст", "options": [_text("text", "Текст", "Го в пати", 120)]},
    "image": {"title": "Картинка или гифка", "options": [_text("file", "Файл", "", 24)]},
}
DATA = {  # живое состояние блока, в шаблон и обмен не попадает
    "series": {"us": 0, "them": 0}, "challenge": {"count": 0}, "counter": {"count": 0}, "timer": {"until": 0.0, "left": None},
}
SAMPLES = {
    "alive": {"us": 1, "them": 4, "size": 5}, "score": {"us": 7, "them": 5, "rounds": [True, True, False, True, False, False, True, True, False, True, False, True]},
    "streak": {"count": 6}, "bet": {"state": "open", "stake": 50, "coef": 1.8, "win": 90},
}


def fields(kind: str) -> list[dict]:
    return [*TYPES[kind]["options"], *COMMON]


def _value(field: dict, value: Any) -> Any:
    kind, label = field["kind"], field["label"]
    if kind == "choice":
        found = next((key for key in field["options"] if str(key) == str(value)), None)
        if found is None:
            raise SceneError(f"{label}: такого варианта нет")
        return found
    if kind == "toggle":
        if not isinstance(value, bool):
            raise SceneError(f"{label}: нужно да или нет")
        return value
    if kind == "color":
        if not isinstance(value, str) or not COLOR.fullmatch(value):
            raise SceneError(f"{label}: нужен цвет вида #ffb224")
        return value.lower()
    if kind == "text":
        text = " ".join(str(value if value is not None else "").split())
        if len(text) > field["max"]:
            raise SceneError(f"{label}: не длиннее {field['max']} символов")
        if field["key"] == "file" and text and not FILE.fullmatch(text):
            raise SceneError("Такой картинки нет")
        return text
    if isinstance(value, bool) or not isinstance(value, int) or not field["min"] <= value <= field["max"]:
        raise SceneError(f"{label}: целое число от {field['min']} до {field['max']}")
    return value


def _share(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise SceneError("Место блока: нужно число")
    return round(min(1.0, max(0.0, value)), 4)


def clean(raw: Any) -> dict:
    """Блок из шаблона, меню или чужого файла. Незнакомое отбрасываем, испорченное не пропускаем."""
    if not isinstance(raw, dict) or raw.get("type") not in TYPES:
        raise SceneError("Неизвестный блок")
    block = {"type": raw["type"], "x": _share(raw.get("x", 0.5)), "y": _share(raw.get("y", 0.5))}
    for field in fields(raw["type"]):
        block[field["key"]] = _value(field, raw.get(field["key"], field["default"]))
    return block


def _preset(*blocks: dict) -> list[dict]:
    return [clean(block) for block in blocks]


PRESETS = {
    "Турнир": _preset(
        {"type": "series", "x": 0.5, "y": 0.105, "best": 3}, {"type": "alive", "x": 0.5, "y": 0.165, "when": "match", "style": "people"},
        {"type": "score", "x": 0.0, "y": 0.4, "when": "round"}),
    "Стример": _preset(
        {"type": "challenge", "x": 0.01, "y": 0.42}, {"type": "streak", "x": 0.01, "y": 0.5}, {"type": "counter", "x": 0.01, "y": 0.57},
        {"type": "bet", "x": 0.01, "y": 0.64, "when": "match"}, {"type": "alive", "x": 0.5, "y": 0.22, "size": 200, "when": "last", "back": 0}),
    "Минимализм": _preset(
        {"type": "series", "x": 0.5, "y": 0.095, "size": 70, "back": 0, "us_name": "", "them_name": ""},
        {"type": "alive", "x": 0.5, "y": 0.14, "size": 70, "back": 0, "when": "match", "style": "bars"}),
}


def image_kind(raw: bytes) -> str | None:
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    return "gif" if raw[:6] in (b"GIF87a", b"GIF89a") else None


class Scene:
    def __init__(self, store: Store, publish: Callable[[dict], None], bet: Callable[[], dict], folder: Path | None = None):
        self._store, self._publish, self._bet, self.folder = store, publish, bet, folder
        self._lock = threading.RLock()
        self._state = {"on": True, "blocks": [], "next": 1, "saved": [], "current": "", **(store.board("scene") or {})}
        self._kind, self._size = "", 5
        self._match: dict | None = None
        self._alive = [5, 5]
        self._exact = False  # живых прислала сама игра: мы наблюдатель
        self._streak, self._round_until = 0, 0.0

    # ---------- сохранение ----------
    def _changed(self, save: bool = True) -> None:
        if save:
            for item in self._state["saved"]:  # открытая сохранённая сцена правится сразу
                if item["name"] == self._state["current"]:
                    item["blocks"] = self._bare(self._state["blocks"])
            with self._store.transaction():
                self._store.save_board("scene", self._state)
        self._publish({"type": "scene"})

    def _block(self, block_id: Any) -> dict:
        for block in self._state["blocks"]:
            if block["id"] == block_id:
                return block
        raise SceneError("Такого блока уже нет")

    def _with_ids(self, blocks: list[dict]) -> list[dict]:
        out = []
        for block in blocks:
            out.append({**copy.deepcopy(block), "id": self._state["next"], "data": copy.deepcopy(DATA.get(block["type"], {}))})
            self._state["next"] += 1
        return out

    @staticmethod
    def _bare(blocks: list[dict]) -> list[dict]:
        return [{key: value for key, value in block.items() if key not in ("id", "data")} for block in blocks]

    # ---------- редактор ----------
    def add(self, kind: Any) -> int:
        with self._lock:
            if len(self._state["blocks"]) >= MAX_BLOCKS:
                raise SceneError(f"Блоков может быть не больше {MAX_BLOCKS}")
            if not isinstance(kind, str):
                raise SceneError("Неизвестный блок")
            block = self._with_ids([clean({"type": kind})])[0]
            self._state["blocks"].append(block)
            self._changed()
            return block["id"]

    def edit(self, block_id: int, values: dict) -> None:
        with self._lock:
            block = self._block(block_id)
            new = clean({**block, **{k: v for k, v in values.items() if k not in ("type", "id", "data")}})
            block.update(new)
            self._changed()

    def copy(self, block_id: int) -> int:
        with self._lock:
            if len(self._state["blocks"]) >= MAX_BLOCKS:
                raise SceneError(f"Блоков может быть не больше {MAX_BLOCKS}")
            source = self._bare([self._block(block_id)])[0]
            block = self._with_ids([{**source, "y": min(1.0, round(source["y"] + 0.06, 4))}])[0]
            self._state["blocks"].append(block)
            self._changed()
            return block["id"]

    def remove(self, block_id: int) -> None:
        with self._lock:
            self._state["blocks"].remove(self._block(block_id))
            self._changed()

    def switch(self, on: bool) -> None:
        with self._lock:
            self._state["on"] = bool(on)
            self._changed()

    # ---------- кнопки и клавиши ----------
    def act(self, block_id: int, action: str, value: Any = 1) -> None:
        with self._lock:
            block, step = self._block(block_id), value if value in (1, -1) else 1
            data, kind = block["data"], block["type"]
            if action == "reset" and kind in DATA:
                block["data"] = copy.deepcopy(DATA[kind])
            elif kind == "series" and action in ("us", "them"):
                need = block["best"] // 2 + 1
                data[action] = min(need, max(0, data[action] + step))
            elif kind in ("counter", "challenge") and action == "add":
                data["count"] = max(0, data["count"] + step)
            elif kind == "timer" and action == "toggle":
                left = self._left(block)
                if data["until"]:
                    data.update(until=0.0, left=left)
                else:
                    data.update(until=time.time() + (left or block["minutes"] * 60), left=None)
            else:
                raise SceneError("Этот блок так не умеет")
            self._changed()

    @staticmethod
    def _left(block: dict) -> float:
        data = block["data"]
        if data["until"]:
            return max(0.0, data["until"] - time.time())
        return block["minutes"] * 60 if data["left"] is None else data["left"]

    def alive(self, side: str, step: int) -> None:
        with self._lock:
            index = 0 if side == "us" else 1
            self._alive[index] = min(self._size, max(0, self._alive[index] + (1 if step > 0 else -1)))
            self._changed(False)

    def count_key(self) -> None:
        with self._lock:
            found = [b for b in self._state["blocks"] if b["type"] == "counter" and b["key"]]
            for block in found:
                block["data"]["count"] += 1
            if found:
                self._changed()

    # ---------- сцены ----------
    def _put(self, name: str, blocks: list[dict]) -> None:
        """Счёт серии и счётчики переезжают в такие же блоки новой сцены."""
        now, names = self._bare(self._state["blocks"]), [item["name"] for item in self._state["saved"]]
        if now and self._state["current"] not in names and now not in PRESETS.values():  # несохранённое не теряем
            saved = [item for item in self._state["saved"] if item["name"] != LOST]
            self._state["saved"] = [*saved, {"name": LOST, "blocks": now}][-MAX_SAVED:]
        old = {}
        for block in self._state["blocks"]:
            old.setdefault(block["type"], block["data"])
        self._state["blocks"] = self._with_ids(blocks)
        for block in self._state["blocks"]:
            if block["type"] in old and block["type"] in DATA:
                block["data"] = copy.deepcopy(old.pop(block["type"]))
                if block["type"] == "series":
                    need = block["best"] // 2 + 1
                    block["data"] = {side: min(need, block["data"][side]) for side in ("us", "them")}
        self._state["current"] = name
        self._changed()

    def preset(self, name: Any) -> None:
        if name not in PRESETS:
            raise SceneError("Такой сцены нет")
        with self._lock:
            self._put("", PRESETS[name])

    def save_as(self, name: Any) -> None:
        name = " ".join(str(name or "").split())
        if not 1 <= len(name) <= 40:
            raise SceneError("Название сцены: от 1 до 40 символов")
        with self._lock:
            saved = [item for item in self._state["saved"] if item["name"] != name]
            if len(saved) >= MAX_SAVED:
                raise SceneError(f"Можно хранить не больше {MAX_SAVED} сцен")
            self._state.update(saved=[*saved, {"name": name, "blocks": self._bare(self._state["blocks"])}], current=name)
            self._changed()

    def load(self, name: Any) -> None:
        with self._lock:
            item = next((s for s in self._state["saved"] if s["name"] == name), None)
            if not item:
                raise SceneError("Такой сцены нет")
            self._put(item["name"], [clean(block) for block in item["blocks"]])

    def forget(self, name: str) -> None:
        with self._lock:
            self._state["saved"] = [item for item in self._state["saved"] if item["name"] != name]
            self._changed()

    def next_scene(self) -> None:
        with self._lock:
            names = [item["name"] for item in self._state["saved"]]
            if names:
                at = names.index(self._state["current"]) + 1 if self._state["current"] in names else 0
                self.load(names[at % len(names)])

    def export(self) -> dict:
        with self._lock:
            blocks, images = self._bare(self._state["blocks"]), {}
            for block in blocks:
                path = self.image_path(block.get("file", ""))
                if path:
                    images[block["file"]] = base64.b64encode(path.read_bytes()).decode()
            if sum(map(len, images.values())) > MAX_FILE:
                raise SceneError("Картинки в сцене слишком большие, чтобы сложить их в один файл")
            return {"cs2grind_scene": 1, "name": self._state["current"] or "Сцена", "blocks": blocks, "images": images}

    def import_file(self, data: Any) -> None:
        if not isinstance(data, dict) or data.get("cs2grind_scene") != 1 or not isinstance(data.get("blocks"), list):
            raise SceneError("Это не файл сцены")
        if len(data["blocks"]) > MAX_BLOCKS:
            raise SceneError(f"Блоков может быть не больше {MAX_BLOCKS}")
        blocks = [clean(block) for block in data["blocks"]]
        images = data.get("images") if isinstance(data.get("images"), dict) else {}
        used = {block["file"] for block in blocks if block.get("file")}
        names = {}
        for old in used & set(images):
            try:
                names[old] = self.save_image(base64.b64decode(str(images[old]), validate=True))
            except binascii.Error:
                raise SceneError("Картинка в файле испорчена") from None
        for block in blocks:
            if block.get("file"):
                block["file"] = names.get(block["file"], "")
        with self._lock:
            base = " ".join(str(data.get("name") or "").split())[:36] or "Чужая сцена"
            names = {item["name"] for item in self._state["saved"]}
            name = next(n for n in (base, *(f"{base} {i}" for i in range(2, 99))) if n not in names)
            self._put("", blocks)
            self.save_as(name)

    # ---------- картинки: только на этом компьютере ----------
    def save_image(self, raw: bytes) -> str:
        kind = image_kind(raw)
        if not kind or not self.folder:
            raise SceneError("Нужна картинка PNG, JPEG, WebP или GIF")
        if len(raw) > MAX_IMAGE:
            raise SceneError("Картинка больше 8 МБ")
        self.folder.mkdir(parents=True, exist_ok=True)
        name = f"{hashlib.sha256(raw).hexdigest()[:16]}.{kind}"
        (self.folder / name).write_bytes(raw)
        return name

    def image_path(self, name: str) -> Path | None:
        if not self.folder or not FILE.fullmatch(name or ""):
            return None
        path = self.folder / name
        return path if path.exists() else None

    # ---------- игра ----------
    def on_fact(self, fact: Fact) -> None:
        with self._lock:
            saved = False
            match fact:
                case MatchMode(kind=kind, enemies=enemies):
                    self._kind, self._size, self._streak, self._round_until = kind, enemies or 5, 0, 0.0
                    self._alive, self._exact = [self._size, self._size], False
                case RoundStart(fresh=fresh) if fresh or not self._kind:
                    self._alive, self._round_until = [self._size, self._size], 0.0
                case Kill(weapon=weapon, headshot=headshot):
                    self._streak += 1
                    if not self._exact and any(b["type"] == "alive" and b["auto"] for b in self._state["blocks"]):
                        self._alive[1] = max(0, self._alive[1] - 1)
                    for block in self._state["blocks"]:
                        if (block["type"] == "challenge" and block["weapon"] in ("", weapon) and (headshot or not block["headshot"])
                                and block["data"]["count"] < block["target"]):
                            block["data"]["count"] += 1
                            saved = True
                case Death():
                    self._streak = 0
                    if not self._exact and any(b["type"] == "alive" and b["auto"] for b in self._state["blocks"]):
                        self._alive[0] = max(0, self._alive[0] - 1)
                case RoundEnd():
                    self._round_until = time.time() + ROUND_SECONDS
                case MatchWin() | MatchLoss():
                    side = "us" if isinstance(fact, MatchWin) else "them"
                    for block in self._state["blocks"]:
                        if block["type"] == "series" and block["auto"] and self._kind in ("", "match"):
                            if max(block["data"].values()) <= block["best"] // 2:  # серия ещё не решена
                                block["data"][side] += 1
                                saved = True
                case _:
                    return
            if self._state["blocks"]:
                self._changed(saved)

    def look(self, match: dict | None, alive: tuple[int, int] | None = None) -> None:
        """После каждого пакета GSI. Говорим только об изменениях."""
        with self._lock:
            new = match and {"us": match["us"], "them": match["them"], "rounds": match["recent"][-24:]}
            exact = alive is not None
            if new == self._match and exact == self._exact and (not exact or list(alive) == self._alive):
                return
            self._match, self._exact = new, exact
            if exact:
                self._alive = list(alive)
            if self._state["blocks"]:
                self._changed(False)

    # ---------- чтение ----------
    def _live(self, block: dict) -> tuple[dict | None, bool | float]:
        """Данные блока и показывать ли его: да, нет или до какого времени."""
        kind, playing = block["type"], self._kind == "match" or self._exact
        data: dict | None = dict(block["data"])
        if kind == "alive":
            data = {"us": self._alive[0], "them": self._alive[1], "size": max(self._size, *self._alive)} if playing else None
        elif kind == "score":
            data = self._match
        elif kind == "streak":
            data = {"count": self._streak}
        elif kind == "timer":
            data = {"until": block["data"]["until"], "left": self._left(block)}
        elif kind == "image":
            path = self.image_path(block["file"])
            data = {"path": str(path)} if path else None
        elif kind == "bet":
            data = self._bet()
        when = block["when"]
        if data is None:
            return None, False
        if when == "match":
            return data, playing
        if when == "round":
            return data, self._round_until
        if when == "last":
            return data, playing and self._alive[0] == 1 and self._alive[1] > 0
        return data, True

    def view(self, sample: bool = False) -> dict:
        """sample: для редактора, где без матча нужны примерные данные."""
        with self._lock:
            blocks = []
            for block in self._state["blocks"]:
                data, show = self._live(block)
                if sample and data is None:
                    data = SAMPLES.get(block["type"], {"path": ""})
                blocks.append({**copy.deepcopy(block), "data": data, "show": show})
            return {"on": self._state["on"], "blocks": blocks, "current": self._state["current"], "alive": list(self._alive), "playing": self._kind == "match" or self._exact}

    def schema(self) -> dict:
        with self._lock:
            return {"types": {kind: {"title": info["title"], "fields": fields(kind)} for kind, info in TYPES.items()},
                    "presets": list(PRESETS), "saved": [item["name"] for item in self._state["saved"]]}

