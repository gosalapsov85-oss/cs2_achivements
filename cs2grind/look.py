"""Внешний вид: мини-панель, карточки, меню.

SCHEMA описывает каждый параметр один раз. По ней проверяются значения, строится страница «Вид»
и берутся значения по умолчанию. Готовый интерфейс (PRESETS) — это набор отличий от них.
"""
from __future__ import annotations

import copy
import re
from typing import Any

FONTS = {
    "narrow": "Sofia узкий", "sofia": "Sofia", "tektur": "Tektur", "pixel": "Пиксельный", "mono": "Моноширинный",
    "russo": "Russo One", "wide": "Unbounded", "system": "Системный",
}
SHAPES = {"slanted": "Косая", "cut": "Срезанные углы", "round": "Скруглённая", "square": "Прямая"}
PATTERNS = {"none": "Без узора", "scan": "Строки экрана", "dots": "Точки", "diagonal": "Диагональ", "grid": "Сетка"}
BLOCKS = {
    "balance": "Баланс", "kd": "K/D за сессию", "hs": "Хедшоты, %", "streak": "Стрик", "earned": "Заработано за сессию",
    "wins": "Победы подряд", "mission": "Текущее задание", "progress": "Ближайшее достижение", "clock": "Часы",
}
SECTIONS = {"hud": "Мини-панель", "cards": "Карточки", "menu": "Меню"}


def _choice(key: str, label: str, default: str, options: dict) -> dict:
    return {"key": key, "label": label, "type": "choice", "default": default, "options": options}


def _range(key: str, label: str, default: float, low: float, high: float, step: float = 1, unit: str = "") -> dict:
    return {"key": key, "label": label, "type": "range", "default": default, "min": low, "max": high, "step": step, "unit": unit}


def _toggle(key: str, label: str, default: bool) -> dict:
    return {"key": key, "label": label, "type": "toggle", "default": default}


def _color(key: str, label: str, default: str) -> dict:
    return {"key": key, "label": label, "type": "color", "default": default}


SCHEMA: dict[str, list[tuple[str, list[dict]]]] = {
    "hud": [
        ("Раскладка", [
            _choice("layout", "Вид", "plates", {
                "plates": "Плашки", "card": "Одна карточка", "line": "Лента в строку", "ring": "Кольцо",
                "lcd": "Экран C4", "clean": "Без фона",
            }),
            {"key": "blocks", "label": "Блоки и порядок", "type": "blocks", "options": BLOCKS,
             "default": ["balance", "kd", "streak", "mission", "progress"]},
            _range("width", "Ширина", 300, 200, 560, 10, "px"),
            _range("gap", "Зазор между блоками", 3, 0, 20, 1, "px"),
            _range("pad", "Отступ внутри", 14, 4, 30, 1, "px"),
            _choice("align", "Сторона", "left", {"left": "Слева направо", "right": "Зеркально"}),
            _toggle("icons", "Иконки у показателей", False),
            _toggle("labels", "Подписи показателей", True),
            _toggle("only_match", "Прятать вне матча", False),
        ]),
        ("Форма", [
            _choice("shape", "Форма", "slanted", SHAPES),
            _range("corner", "Скос или скругление", 10, 0, 30, 1, "px"),
            _range("border", "Рамка", 0, 0, 6, 1, "px"),
            _color("border_color", "Цвет рамки", "#364257"),
            _range("stripe", "Цветная полоса сбоку", 0, 0, 12, 1, "px"),
            _choice("pattern", "Узор", "none", PATTERNS),
            _range("bar", "Толщина прогресса", 6, 2, 14, 1, "px"),
        ]),
        ("Цвета", [
            _color("accent", "Акцент", "#ffb224"),
            _color("bg", "Фон", "#10141b"),
            _color("bg2", "Фон внизу (градиент)", "#10141b"),
            _range("bg_opacity", "Плотность фона", 93, 0, 100, 1, "%"),
            _color("text", "Текст", "#f2f1ec"),
            _color("muted", "Второстепенный текст", "#aeb9c9"),
            _color("good", "Начисление", "#58d68d"),
            _color("bad", "Списание", "#ff6b63"),
            _toggle("plate", "Баланс на цветной плашке", True),
        ]),
        ("Текст", [
            _choice("font", "Шрифт чисел и названий", "narrow", FONTS),
            _choice("font_small", "Шрифт подписей", "sofia", FONTS),
            _range("size", "Размер текста", 100, 70, 150, 5, "%"),
            _range("number_size", "Размер баланса", 100, 60, 200, 5, "%"),
            _toggle("upper", "Заглавные буквы", False),
            _range("shadow", "Тень текста", 0, 0, 4, 1, "px"),
        ]),
        ("Движение", [
            _choice("credit", "Начисление", "slide", {
                "slide": "Выезжает сбоку", "rise": "Всплывает", "swap": "Вместо баланса", "none": "Не показывать",
            }),
            _range("credit_seconds", "Сколько видно начисление", 1.6, 0.6, 5, 0.2, "с"),
            _toggle("count_up", "Прокрутка цифр баланса", True),
            _toggle("flash", "Вспышка при начислении", False),
        ]),
    ],
    "cards": [
        ("Раскладка", [
            _choice("layout", "Вид", "plate", {
                "plate": "Иконка слева", "banner": "Баннер по центру", "compact": "Строка", "tile": "Предмет из кейса",
            }),
            _range("width", "Ширина", 430, 200, 760, 10, "px"),
            _range("size", "Размер текста", 100, 70, 150, 5, "%"),
            _range("gap", "Зазор между карточками", 10, 0, 40, 1, "px"),
            _range("max_visible", "Сколько видно сразу", 3, 1, 5),
            _toggle("show_label", "Редкость", True),
            _toggle("show_description", "Описание", True),
            _toggle("show_reward", "Награда", True),
        ]),
        ("Форма и цвета", [
            _choice("shape", "Форма", "slanted", SHAPES),
            _range("corner", "Скос или скругление", 16, 0, 40, 1, "px"),
            _range("border", "Рамка", 0, 0, 6, 1, "px"),
            _choice("pattern", "Узор", "none", PATTERNS),
            _choice("color_mode", "Цвет карточки", "rarity", {"rarity": "По редкости", "accent": "Всегда акцентный"}),
            _color("accent", "Акцент", "#ffb224"),
            _color("bg", "Фон", "#10141b"),
            _range("bg_opacity", "Плотность фона", 95, 0, 100, 1, "%"),
            _color("text", "Текст", "#f2f1ec"),
            _color("muted", "Описание", "#aeb9c9"),
            _choice("font", "Шрифт названия", "narrow", FONTS),
            _choice("font_small", "Шрифт подписей", "sofia", FONTS),
        ]),
        ("Появление", [
            _choice("enter", "Анимация", "unfold", {
                "unfold": "Раскрывается", "drop": "Падает сверху", "zoom": "Влетает в экран", "fade": "Проявляется",
            }),
            _range("shards", "Осколки", 100, 0, 300, 10, "%"),
            _toggle("rays", "Лучи у редких", True),
            _toggle("shine", "Блик", True),
            _toggle("flash", "Вспышка", True),
            _toggle("shake", "Тряска у мифических", True),
        ]),
    ],
    "menu": [
        ("Раскладка", [
            _choice("nav", "Разделы", "top", {"top": "Сверху", "side": "Слева", "bottom": "Снизу"}),
            _range("width", "Ширина страницы", 1240, 800, 1920, 20, "px"),
            _range("zoom", "Масштаб", 100, 70, 150, 5, "%"),
            _range("shade", "Затемнение игры за меню", 62, 0, 95, 1, "%"),
            _choice("tiles", "Плитки", "flat", {"flat": "Плоские", "outline": "Контуром", "bevel": "Объёмные, как в 1.6"}),
            _range("radius", "Скругление", 5, 0, 26, 1, "px"),
        ]),
        ("Цвета", [
            _color("accent", "Акцент", "#ffb224"),
            _color("bg", "Фон", "#171c25"),
            _color("top", "Полоса разделов", "#10141b"),
            _color("panel", "Блоки", "#212936"),
            _color("raised", "Кнопки", "#2c3647"),
            _color("line", "Линии", "#364257"),
            _color("text", "Текст", "#f2f1ec"),
            _color("muted", "Второстепенный текст", "#9fabbd"),
            _choice("pattern", "Узор на фоне", "none", PATTERNS),
        ]),
        ("Текст и эффекты", [
            _choice("font", "Шрифт заголовков", "narrow", FONTS),
            _choice("font_small", "Основной шрифт", "sofia", FONTS),
            _toggle("upper", "Заголовки заглавными", False),
            _range("glow", "Свечение кейсов", 100, 0, 200, 10, "%"),
            _range("effects", "Монеты и искры", 100, 0, 300, 10, "%"),
        ]),
    ],
}
FIELDS = {section: {f["key"]: f for _, fields in groups for f in fields} for section, groups in SCHEMA.items()}
DEFAULT_LOOK = {section: {key: f["default"] for key, f in fields.items()} for section, fields in FIELDS.items()}


# id: (название, пояснение, отличия от значений по умолчанию)
PRESETS: dict[str, tuple[str, str, dict]] = {
    "plates": ("Плашки", "Косые плашки и янтарь", {}),
    "c4": ("Экран C4", "Зелёный дисплей бомбы", {
        "hud": dict(layout="lcd", shape="round", corner=7, border=2, border_color="#3b3f3c", accent="#5fae57", bg="#161917",
                    bg2="#0c0e0d", bg_opacity=100, font="pixel", font_small="pixel", size=115, pattern="scan", credit="swap",
                    good="#0d2b10", bad="#4b0c0c", plate=False, upper=True),
        "cards": dict(layout="compact", shape="round", corner=6, border=2, color_mode="accent", accent="#5fae57", bg="#0e1a10",
                      font="pixel", font_small="pixel", size=120, pattern="scan", enter="fade", shards=0, shake=False,
                      text="#c9f5c2", muted="#86b780", width=460),
        "menu": dict(accent="#6fc466", bg="#121512", top="#0b0d0b", panel="#1b201b", raised="#29302a", line="#3b463c",
                     muted="#9db39c", font="tektur", font_small="tektur", pattern="scan", radius=3),
    }),
    "game": ("Как в CS2", "Без фона, как родной интерфейс", {
        "hud": dict(layout="clean", shape="square", bg_opacity=0, accent="#e9e4d4", text="#f4f2ea", muted="#c9c9c2", font="sofia",
                    font_small="sofia", shadow=2, plate=False, credit="rise", bar=4, gap=0, pad=4, icons=True, labels=False, width=260),
        "cards": dict(layout="compact", shape="square", corner=0, bg="#1b1d20", bg_opacity=80, font="sofia", enter="fade",
                      shards=0, rays=False, shake=False, width=420),
        "menu": dict(accent="#e9e4d4", bg="#1c1f23", top="#131518", panel="#272b31", raised="#363b43", line="#454b55",
                     muted="#a8adb5", font="sofia", radius=2, glow=40),
    }),
    "retro": ("CS 1.6", "Оливковые окна с фаской", {
        "hud": dict(layout="card", shape="square", corner=0, border=2, border_color="#889180", bg="#4c5844", bg2="#3e4637",
                    bg_opacity=97, accent="#d8c25a", text="#eef0e6", muted="#b8c2ad", good="#c4f08a", font="system",
                    font_small="system", size=95, plate=False, credit="swap", bar=10),
        "cards": dict(layout="compact", shape="square", corner=0, border=2, color_mode="accent", accent="#d8c25a", bg="#4c5844",
                      text="#eef0e6", muted="#c3ccb8", font="system", font_small="system", enter="fade", shards=0, rays=False,
                      shine=False, flash=False, shake=False),
        "menu": dict(accent="#d8c25a", bg="#3e4637", top="#4c5844", panel="#4c5844", raised="#5a6750", line="#889180",
                     text="#eef0e6", muted="#bac4af", font="system", font_small="system", radius=0, tiles="bevel", glow=20),
    }),
    "line": ("Лента", "Одна строка, не закрывает обзор", {
        "hud": dict(layout="line", shape="round", corner=20, accent="#6fd0ff", bg="#0d1722", bg2="#0d1722", bg_opacity=88,
                    font="tektur", font_small="tektur", size=90, gap=6, credit="swap", blocks=["balance", "kd", "streak", "mission"]),
        "cards": dict(layout="compact", shape="round", corner=28, bg="#0d1722", font="tektur", font_small="tektur", enter="drop",
                      width=480, size=95),
        "menu": dict(accent="#6fd0ff", bg="#101a26", top="#0a121b", panel="#182636", raised="#24374c", line="#31475f",
                     muted="#94abc2", font="tektur", font_small="sofia", radius=16),
    }),
    "ring": ("Прибор", "Круговой прогресс вокруг баланса", {
        "hud": dict(layout="ring", shape="round", corner=12, accent="#b6ea4a", bg="#12160d", bg2="#1b2114", font="russo",
                    font_small="sofia", width=330, plate=False, credit="swap", flash=True, blocks=["balance", "kd", "streak", "progress"]),
        "cards": dict(layout="banner", shape="round", corner=20, bg="#12160d", font="russo", width=460, enter="zoom"),
        "menu": dict(accent="#b6ea4a", bg="#14180f", top="#0d100a", panel="#1f2518", raised="#2f3824", line="#414d32",
                     muted="#a6b295", font="russo", radius=12, nav="side"),
    }),
    "sunset": ("Закат", "Мягкие формы, розовый и слива", {
        "hud": dict(layout="card", shape="round", corner=20, accent="#ff8f70", bg="#4a1f3d", bg2="#231233", bg_opacity=94,
                    text="#fff1ea", muted="#d9adbd", good="#ffd27a", font="russo", size=95, flash=True, credit="slide", stripe=0),
        "cards": dict(layout="plate", shape="round", corner=22, bg="#331a35", text="#fff1ea", muted="#dbb4c4", font="russo",
                      size=90, enter="zoom", shards=160),
        "menu": dict(accent="#ff8f70", bg="#23142c", top="#180d20", panel="#35203f", raised="#4c2d54", line="#653d69",
                     text="#fff1ea", muted="#cca3bd", font="russo", radius=20, glow=150),
    }),
    "press": ("Газета", "Светлый, чёрное на бумаге", {
        "hud": dict(layout="card", shape="square", corner=0, border=2, border_color="#191714", accent="#c8321f", bg="#efeadf",
                    bg2="#e4ddce", bg_opacity=97, text="#191714", muted="#5f594f", good="#1b7a3d", bad="#b3261e", font="narrow",
                    size=110, plate=False, stripe=8, credit="swap", bar=4),
        "cards": dict(layout="plate", shape="square", corner=0, border=2, bg="#efeadf", text="#191714", muted="#5f594f",
                      enter="unfold", shards=0, rays=False, shine=False, shake=False),
        "menu": dict(accent="#c8321f", bg="#e9e3d6", top="#191714", panel="#f6f2e9", raised="#dcd4c3", line="#b7ad9a",
                     text="#191714", muted="#5f594f", font="narrow", radius=0, tiles="outline", glow=30, upper=True),
    }),
    "terminal": ("Терминал", "Строки консоли на чёрном", {
        "hud": dict(layout="card", shape="square", corner=0, border=1, border_color="#2c6e3f", accent="#4dff88", bg="#050a06",
                    bg2="#050a06", bg_opacity=92, text="#c8ffd8", muted="#5fae78", good="#4dff88", font="mono", font_small="mono",
                    size=85, pattern="scan", plate=False, credit="rise", bar=8),
        "cards": dict(layout="compact", shape="square", corner=0, border=1, color_mode="accent", accent="#4dff88", bg="#050a06",
                      text="#c8ffd8", muted="#5fae78", font="mono", font_small="mono", size=85, pattern="scan", enter="fade",
                      shards=0, rays=False, shake=False, width=500),
        "menu": dict(accent="#4dff88", bg="#050a06", top="#030503", panel="#0b150d", raised="#152819", line="#23502f",
                     text="#c8ffd8", muted="#6fb886", font="mono", font_small="mono", radius=0, tiles="outline", pattern="scan"),
    }),
    "roller": ("Хайроллер", "Зелёное сукно и золото", {
        "hud": dict(layout="plates", shape="cut", corner=9, border=1, border_color="#c9a24a", accent="#e6bd5c", bg="#0d2b20",
                    bg2="#071a13", bg_opacity=96, text="#fbf3dc", muted="#9dbcaa", good="#ffe08a", font="wide", font_small="sofia",
                    size=95, width=350, flash=True, blocks=["balance", "earned", "wins", "mission"]),
        "cards": dict(layout="banner", shape="cut", corner=18, border=2, bg="#0b241b", text="#fbf3dc", muted="#a9c4b4", font="wide",
                      size=95, width=520, enter="zoom", shards=220),
        "menu": dict(accent="#e6bd5c", bg="#0a2018", top="#06150f", panel="#113226", raised="#1c4838", line="#2f6350",
                     text="#fbf3dc", muted="#9dbcaa", font="wide", radius=8, pattern="diagonal", glow=140, effects=200),
    }),
    "strike": ("Штурм", "Красный, жёсткие срезы, полосы", {
        "hud": dict(layout="plates", shape="cut", corner=12, stripe=6, accent="#ff4438", bg="#160d0e", bg2="#2a0f11",
                    muted="#c9a5a2", font="tektur", font_small="tektur", size=95, pattern="diagonal", plate=False, gap=5, icons=True,
                    upper=True, width=340, flash=True, blocks=["balance", "kd", "hs", "streak", "mission"]),
        "cards": dict(layout="plate", shape="cut", corner=18, bg="#1a0d0e", font="tektur", font_small="tektur", size=90,
                      pattern="diagonal", enter="drop", shards=180, width=470),
        "menu": dict(accent="#ff4438", bg="#160e10", top="#0c0708", panel="#24161a", raised="#3a2025", line="#573038",
                     muted="#c09a9c", font="tektur", font_small="sofia", radius=0, pattern="diagonal", upper=True),
    }),
    "tiny": ("Только цифры", "Самый незаметный", {
        "hud": dict(layout="clean", bg_opacity=0, accent="#f2f1ec", plate=False, shadow=2, blocks=["balance"], credit="swap",
                    number_size=80, pad=4, gap=0, width=200),
        "cards": dict(layout="compact", bg_opacity=70, enter="fade", shards=0, rays=False, shine=False, flash=False, shake=False,
                      show_description=False, width=360, size=90),
        "menu": dict(accent="#f2f1ec", bg="#17181a", top="#101113", panel="#222427", raised="#303337", line="#43474c",
                     muted="#a5a9af", glow=0, effects=40),
    }),
}
MAX_SAVED = 30


class LookError(ValueError):
    pass


def check(section: str, key: str, value: Any) -> Any:
    field = FIELDS.get(section, {}).get(key) if isinstance(key, str) else None
    if not field:
        raise LookError(f"Неизвестный параметр: {section}.{key}")
    kind, label = field["type"], field["label"]
    if kind == "toggle" and isinstance(value, bool):
        return value
    if kind == "choice" and isinstance(value, str) and value in field["options"]:
        return value
    if kind == "color" and isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return value.lower()
    if kind == "range" and isinstance(value, (int, float)) and not isinstance(value, bool) and field["min"] <= value <= field["max"]:
        return value
    if kind == "blocks" and isinstance(value, list) and all(isinstance(v, str) and v in BLOCKS for v in value) \
            and len(set(value)) == len(value):
        return list(value)
    raise LookError(f"{label}: недопустимое значение")


def full(look: Any, strict: bool = False) -> dict:
    """Дополняет значениями по умолчанию. Битое значение из config.json не должно ронять оверлей."""
    out = copy.deepcopy(DEFAULT_LOOK)
    if not isinstance(look, dict) or (strict and not set(look) <= set(SECTIONS)):
        if strict:
            raise LookError("Это не код интерфейса")
        return out
    for section, values in look.items():
        if section not in out or not isinstance(values, dict):
            if strict:
                raise LookError("Это не код интерфейса")
            continue
        for key, value in values.items():
            try:
                out[section][key] = check(section, key, value)
            except LookError:
                if strict:
                    raise
    return out


def preset(name: str) -> dict:
    if name not in PRESETS:
        raise LookError("Такого интерфейса нет")
    return full(PRESETS[name][2])
