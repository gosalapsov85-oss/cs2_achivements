"""Горячие клавиши для Windows без перехвата ввода.

Перехват (WH_KEYBOARD_LL, так делает pynput) заставляет каждое нажатие в системе ждать ответа программы:
пока она занята, клавиатура отстаёт и в игре тоже. Здесь мы только спрашиваем, нажата ли нужная клавиша.
"""
from __future__ import annotations

from typing import Callable

MODIFIERS = {"shift": 0x10, "ctrl": 0x11, "alt": 0x12}
CODES = {
    **{f"f{n}": 0x6F + n for n in range(1, 25)}, "pause": 0x13, "page_up": 0x21, "page_down": 0x22, "end": 0x23, "home": 0x24,
    "insert": 0x2D, "delete": 0x2E, "scroll_lock": 0x91,
}


def parse(key: str) -> tuple[int, frozenset[int]]:
    """"Ctrl+F9" -> код клавиши и коды зажатых вместе с ней."""
    *held, main = [part.strip().lower() for part in key.split("+")]
    code = ord(main.upper()) if len(main) == 1 and main.isascii() and main.isalnum() else CODES[main]
    return code, frozenset(MODIFIERS[name] for name in held)


class KeyWatch:
    """state — GetAsyncKeyState: старший бит «нажата сейчас», младший «нажимали с прошлого вопроса»."""

    def __init__(self, bindings: dict[str, str], state: Callable[[int], int]):
        self._state = state
        self._keys: dict[int, list[tuple[frozenset[int], str]]] = {}
        for action, key in bindings.items():
            if key:
                code, held = parse(key)
                self._keys.setdefault(code, []).append((held, action))
        for choices in self._keys.values():
            choices.sort(key=lambda item: -len(item[0]))  # Ctrl+F9 важнее просто F9
        # Клавишу могли назначить только что и ещё держать: это не нажатие.
        self._down = {code: bool(state(code) & 0x8000) for code in self._keys}

    def poll(self) -> list[str]:
        out = []
        for code, choices in self._keys.items():
            now = self._state(code)
            down, before = bool(now & 0x8000), self._down[code]
            self._down[code] = down
            if before or not (down or now & 1):  # короткое нажатие между вопросами видно по младшему биту
                continue
            for held, action in choices:
                if all(self._state(modifier) & 0x8000 for modifier in held):
                    out.append(action)
                    break
        return out
