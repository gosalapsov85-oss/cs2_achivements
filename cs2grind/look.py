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
    "russo": "Russo One", "wide": "Unbounded", "dela": "Dela Gothic", "yeseva": "Yeseva One",
    "block": "Rubik Mono", "jost": "Jost", "system": "Системный",
}
SHAPES = {"slanted": "Косая", "cut": "Срезанные углы", "round": "Скруглённая", "square": "Прямая"}
PATTERNS = {"none": "Без узора", "scan": "Строки экрана", "dots": "Точки", "diagonal": "Диагональ", "grid": "Сетка"}
MENU_PATTERNS = {**PATTERNS, "rays": "Лучи", "checks": "Шахматка", "waves": "Слои", "cross": "Кресты", "carbon": "Карбон", "hazard": "Опасная зона"}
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
            _choice("nav", "Разделы", "side", {"side": "Слева", "rail": "Слева узко", "top": "Сверху", "bottom": "Снизу"}),
            _range("width", "Ширина страницы", 1240, 800, 1920, 20, "px"),
            _range("zoom", "Масштаб", 100, 70, 150, 5, "%"),
            _range("shade", "Затемнение игры за меню", 62, 0, 95, 1, "%"),
            _choice("tiles", "Плитки", "flat", {"flat": "Плоские", "outline": "Контуром", "bevel": "Объёмные, как в 1.6",
                                                   "hard": "С жёсткой тенью", "cut": "Срезанный угол", "glow": "Светящийся край"}),
            _range("radius", "Скругление", 5, 0, 26, 1, "px"),
        ]),
        ("Цвета", [
            _color("accent", "Акцент", "#ffb224"),
            _color("bg", "Фон", "#171c25"),
            _color("bg2", "Фон внизу (градиент)", "#171c25"),
            _color("top", "Полоса разделов", "#10141b"),
            _color("panel", "Блоки", "#212936"),
            _color("raised", "Кнопки", "#2c3647"),
            _color("line", "Линии", "#364257"),
            _color("text", "Текст", "#f2f1ec"),
            _color("muted", "Второстепенный текст", "#9fabbd"),
            _choice("pattern", "Узор на фоне", "none", MENU_PATTERNS),
        ]),
        ("Текст и эффекты", [
            _choice("font", "Шрифт заголовков", "narrow", FONTS),
            _choice("font_small", "Основной шрифт", "sofia", FONTS),
            _choice("title", "Заголовок страницы", "plain", {"plain": "Простой", "slab": "На плашке", "line": "С чертой", "ghost": "Контуром", "center": "По центру"}),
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

def _theme(name: str, note: str, colors: str, fonts: str, hud: dict, cards: dict, menu: dict) -> tuple[str, str, dict]:
    """Интерфейс из одной палитры. colors: акцент, фон, фон внизу, полоса разделов, блоки, кнопки, линии, текст, второй текст."""
    accent, bg, bg2, top, panel, raised, line, text, muted = (f"#{c}" for c in colors.split())
    big, small = fonts.split()
    light = int(panel[1:3], 16) * 0.3 + int(panel[3:5], 16) * 0.59 + int(panel[5:7], 16) * 0.11 > 125
    money = dict(good="#1b7a3d", bad="#b3261e") if light else {}
    base = dict(accent=accent, text=text, muted=muted, font=big, font_small=small)
    return name, note, {
        "hud": {**base, **money, "bg": panel, "bg2": bg, "border_color": line, **hud},
        "cards": {**base, **(dict(color_mode="accent") if light else {}), "bg": panel, **cards},
        "menu": {**base, "bg": bg, "bg2": bg2, "top": top, "panel": panel, "raised": raised, "line": line, **menu},
    }


PRESETS |= {
    "comic": _theme("Комикс", "Жёлтый разворот, толстая обводка", "d9281e ffd93b ffc61a 15120b ffffff ffe98a 15120b 15120b 5a4d22", "dela sofia",
                    dict(layout="card", shape="square", border=3, size=85, width=320, plate=True, credit="rise", flash=True),
                    dict(layout="plate", shape="square", border=3, size=85, enter="drop", shards=180, pattern="dots"),
                    dict(tiles="hard", title="slab", pattern="dots", radius=0, upper=True)),
    "poster": _theme("Плакат", "Конструктивизм: красный, крем и лучи", "c9261b efe3cb e3d2b0 a81c13 f9f1e0 e2d1af 2a1a14 2a1a14 6d5646", "block jost",
                     dict(layout="plates", shape="slanted", corner=16, size=90, width=340, upper=True, pattern="diagonal"),
                     dict(layout="banner", shape="slanted", corner=22, size=85, width=520, enter="zoom", pattern="diagonal"),
                     dict(title="slab", pattern="rays", radius=0, nav="top")),
    "blueprint": _theme("Чертёж", "Синька, сетка и тонкие линии", "ffe35c 123a6b 0e2f58 0c2a50 174479 1f5390 6f9bd0 eaf3ff b3cdec", "mono mono",
                        dict(layout="card", shape="square", corner=0, border=1, size=85, pattern="grid", plate=False, bar=3, credit="swap"),
                        dict(layout="compact", shape="square", corner=0, border=1, size=85, pattern="grid", enter="fade", shards=0, width=500, color_mode="accent"),
                        dict(tiles="outline", pattern="grid", radius=0, title="line")),
    "arcade": _theme("Игровой автомат", "Крупный пиксель и шахматка", "ffe600 14202b 0b131b 0b131b 1e3040 2b4457 3f617a f4fbff a4bfd2", "pixel pixel",
                     dict(layout="plates", shape="square", corner=0, border=2, size=115, gap=5, upper=True, flash=True, credit="rise", bar=10),
                     dict(layout="tile", shape="square", corner=0, border=3, size=115, width=260, enter="drop", shards=200),
                     dict(tiles="hard", pattern="checks", radius=0, upper=True, effects=180)),
    "mono": _theme("Чёрно-белый", "Настоящий чёрный, белые буквы", "ffffff 000000 000000 000000 0c0c0c 242424 5c5c5c ffffff a8a8a8", "dela jost",
                   dict(layout="clean", size=85, bg_opacity=0, shadow=2, plate=False, credit="swap", labels=True),
                   dict(layout="compact", shape="square", corner=0, border=2, size=85, color_mode="accent", rays=False, shake=False, enter="unfold", shards=60),
                   dict(tiles="outline", radius=0, glow=0, title="ghost")),
    "neon": _theme("Неон", "Вишнёвая вывеска в чёрной витрине", "ff2e88 14070f 090307 090307 210c19 3a162c 7a2350 ffeaf3 d59ab6", "tektur sofia",
                   dict(layout="card", shape="round", corner=12, border=2, border_color="#ff2e88", size=95, plate=False, flash=True, credit="swap"),
                   dict(layout="plate", shape="round", corner=16, border=2, size=90, enter="zoom", shards=200),
                   dict(tiles="glow", radius=12, glow=170, title="line")),
    "dust": _theme("Пески", "Песчаник и бирюзовая дверь", "1c6378 dcc094 d0ae7c 463220 efdcb8 d9bd8c a88453 2c1f12 57401f", "dela jost",
                   dict(layout="plates", shape="cut", corner=10, size=88, width=320, border=1),
                   dict(layout="plate", shape="cut", corner=16, border=1, enter="drop", shards=140),
                   dict(tiles="cut", pattern="waves", radius=3)),
    "inferno": _theme("Инферно", "Черепица, печь и вечер", "ff8a3d 34170f 1a0b08 1a0b08 47221a 643026 8a4a38 ffeedd dfae95", "yeseva sofia",
                      dict(layout="card", shape="round", corner=8, size=95, stripe=6, plate=False, flash=True),
                      dict(layout="plate", shape="round", corner=8, size=92, enter="zoom", shards=190),
                      dict(radius=8, glow=150, pattern="waves")),
    "nuke": _theme("Реактор", "Жёлто-чёрная опасная зона", "f7d417 1b1c17 11120e 11120e 282a22 3b3e32 5b5f4b f6f6ea b8bba4", "block sofia",
                   dict(layout="plates", shape="cut", corner=10, size=85, width=340, pattern="diagonal", upper=True, stripe=8, plate=False, icons=True),
                   dict(layout="banner", shape="cut", corner=16, size=80, width=500, pattern="diagonal", enter="drop"),
                   dict(tiles="cut", pattern="hazard", radius=0, title="slab", upper=True)),
    "anubis": _theme("Анубис", "Лазурит и сусальное золото", "e6bd62 10284a 081427 081427 183760 23497b 3f6699 fdf5e0 a9bfdc", "yeseva jost",
                     dict(layout="ring", shape="round", corner=10, size=95, width=340, plate=False, credit="swap", blocks=["balance", "kd", "streak", "progress"]),
                     dict(layout="banner", shape="cut", corner=20, border=2, size=90, width=500, enter="unfold", shards=150),
                     dict(tiles="outline", pattern="cross", radius=2, title="center")),
    "vertigo": _theme("Высота", "Небо, стекло и сигнальный оранжевый", "c43d14 e1eaf0 c6d6e1 22323f ffffff d8e3ea a9bdca 17252f 465963", "jost jost",
                      dict(layout="line", shape="round", corner=16, size=90, gap=6, credit="swap", blocks=["balance", "kd", "streak", "mission"]),
                      dict(layout="compact", shape="round", corner=20, size=90, width=480, enter="drop", shards=60),
                      dict(radius=14, pattern="diagonal", nav="top")),
    "velvet": _theme("Бархат", "Бордо, латунь и вечерняя антиква", "dcb56c 330a17 180409 180409 47101f 63192c 8a3a4b fff1e2 d8a3a6", "yeseva jost",
                     dict(layout="card", shape="round", corner=4, border=1, border_color="#dcb56c", size=95, width=320, credit="slide"),
                     dict(layout="banner", shape="round", corner=4, border=1, size=95, width=520, enter="unfold", shards=160),
                     dict(radius=3, title="center", glow=130, effects=180)),
    "ice": _theme("Лёд", "Светлый, холодный и мягкий", "0b6a9c e9f3f8 cfe3ee 12394f fcfeff d9eaf3 a9c8d9 10242f 4a6675", "jost jost",
                  dict(layout="card", shape="round", corner=18, size=92, plate=True, credit="swap"),
                  dict(layout="plate", shape="round", corner=24, size=90, enter="fade", shards=80),
                  dict(radius=20, pattern="none", glow=60)),
    "sakura": _theme("Сакура", "Розовая бумага и вишнёвые чернила", "b01f4b fbeaed f2cad4 6b1631 fffafa f6d5dc d8a0ae 3a1722 7d4a59", "yeseva sofia",
                     dict(layout="card", shape="round", corner=14, size=95, stripe=5, plate=False, credit="rise"),
                     dict(layout="plate", shape="round", corner=20, size=90, enter="drop", shards=200),
                     dict(radius=16, pattern="dots", title="line")),
    "jungle": _theme("Джунгли", "Хаки, трава и трафарет", "d5e25c 212b1b 11170d 11170d 2d3a25 425236 5f7350 f2f6e2 b3c29c", "tektur sofia",
                     dict(layout="plates", shape="cut", corner=9, size=98, width=320, pattern="dots", credit="slide"),
                     dict(layout="plate", shape="cut", corner=14, size=95, pattern="dots", enter="unfold"),
                     dict(tiles="cut", pattern="waves", radius=2)),
    "steel": _theme("Сталь", "Фрезерованный металл с фасками", "ff9130 3d4349 24282c 1c1f22 4b5259 616a73 7d8790 f7f8f9 c6ccd2", "russo sofia",
                    dict(layout="plates", shape="round", corner=3, border=2, size=92, gap=4, icons=True, width=330),
                    dict(layout="plate", shape="round", corner=4, border=2, size=88, enter="drop", pattern="scan"),
                    dict(tiles="bevel", pattern="carbon", radius=4)),
    "coffee": _theme("Кофейня", "Тёплый, спокойный, без вспышек", "ecc79e 281e18 1b1410 1b1410 382b23 4e3d32 6c5747 fbf1e6 c5ab95", "jost jost",
                     dict(layout="card", shape="round", corner=14, size=92, plate=False, credit="swap", bar=4),
                     dict(layout="compact", shape="round", corner=18, size=92, width=460, enter="fade", shards=0, rays=False, shake=False, flash=False),
                     dict(radius=16, glow=40, effects=60)),
    "radio": _theme("Радиоточка", "Крашеные стены и слоновая кость", "ecdcae 34463f 25332e 1e2925 425850 557067 718d83 f7f3e2 bfccc0", "russo jost",
                    dict(layout="lcd", shape="round", corner=8, border=2, border_color="#1e2925", accent="#e6c266", good="#2f3a08", bad="#5a1408", plate=False, size=100, credit="swap"),
                    dict(layout="compact", shape="round", corner=6, border=2, size=95, width=460, enter="fade", shards=40),
                    dict(tiles="bevel", radius=8, pattern="scan")),
    "taxi": _theme("Такси", "Шашечки и жёлтая крыша", "f6c324 1d1d1d 131313 f6c324 2b2b2b 414141 606060 ffffff b9b9b9", "russo sofia",
                   dict(layout="line", shape="slanted", corner=10, size=92, gap=5, credit="swap", blocks=["balance", "kd", "streak", "mission"]),
                   dict(layout="plate", shape="slanted", corner=16, size=88, enter="unfold"),
                   dict(pattern="checks", radius=2, nav="top", title="plain")),
    "deep": _theme("Глубина", "Тёмная вода и живой коралл", "ff9b73 07303b 02151b 02151b 0d404e 165868 2a7486 eefbfd 9cc6d0", "wide sofia",
                   dict(layout="ring", shape="round", corner=20, size=90, width=350, plate=False, credit="swap", flash=True, blocks=["balance", "kd", "streak", "progress"]),
                   dict(layout="plate", shape="round", corner=26, size=85, enter="zoom", shards=180),
                   dict(radius=24, pattern="waves", glow=130, nav="rail")),
    "notebook": _theme("Тетрадь", "Клетка и синяя ручка", "2343a8 f8f6ee efecdf 1f3278 fffefa e6e6ef 9aa6cf 1d2a4d 5a658a", "yeseva jost",
                       dict(layout="card", shape="square", corner=0, border=1, size=100, plate=False, pattern="grid", credit="rise"),
                       dict(layout="plate", shape="square", corner=0, border=1, size=98, enter="unfold", shards=40, rays=False, shake=False),
                       dict(tiles="outline", pattern="grid", radius=3, title="line")),
    "ingot": _theme("Слиток", "Чёрная касса и литое золото", "f5c542 1c170b 0d0a04 0d0a04 2b2410 40361a 6b5a28 fff6d8 cdbb85", "dela sofia",
                    dict(layout="plates", shape="cut", corner=8, border=1, border_color="#f5c542", size=85, width=340, flash=True, blocks=["balance", "earned", "wins", "streak"]),
                    dict(layout="tile", shape="cut", corner=14, border=2, size=88, width=270, enter="zoom", shards=260),
                    dict(tiles="bevel", radius=4, pattern="diagonal", glow=170, effects=240)),
    "broadcast": _theme("Эфир", "Как графика на турнире", "ff5a2b 0c2358 071538 071538 14327a 1e4499 3a62bd ffffff b4c7f0", "narrow sofia",
                        dict(layout="line", shape="slanted", corner=12, size=100, gap=4, upper=True, credit="swap", blocks=["balance", "kd", "hs", "streak"]),
                        dict(layout="banner", shape="slanted", corner=20, width=560, enter="unfold", shards=120),
                        dict(tiles="cut", title="slab", radius=0, upper=True, nav="top", pattern="diagonal")),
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
    menu = look.get("menu")
    if isinstance(menu, dict) and "bg" in menu and "bg2" not in menu:  # до 0.3 фон был одного цвета
        out["menu"]["bg2"] = out["menu"]["bg"]
    return out


def preset(name: str) -> dict:
    if name not in PRESETS:
        raise LookError("Такого интерфейса нет")
    return full(PRESETS[name][2])
