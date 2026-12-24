"""Где на экране CS2. Спрашиваем только у Windows: заголовок и размер окна, как это делает панель задач.

Процесс игры не открывается, её память и файлы не читаются.
"""
from __future__ import annotations

import sys

from PyQt6.QtCore import QObject, QPoint, QRect, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication

TITLE = "Counter-Strike 2"


class _Windows:
    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self._byref, self._rect, self._point = ctypes.byref, wintypes.RECT, wintypes.POINT
        user = self._user = ctypes.WinDLL("user32")
        # Без типов 64-битный HWND обрезался бы до 32 бит.
        user.FindWindowW.argtypes, user.FindWindowW.restype = (wintypes.LPCWSTR, wintypes.LPCWSTR), wintypes.HWND
        user.GetForegroundWindow.restype = wintypes.HWND
        for name, extra in (("IsIconic", ()), ("SetForegroundWindow", ()), ("GetClientRect", (ctypes.POINTER(wintypes.RECT),)),
                            ("ClientToScreen", (ctypes.POINTER(wintypes.POINT),))):
            getattr(user, name).argtypes = (wintypes.HWND, *extra)
        user.SwitchToThisWindow.argtypes, user.SwitchToThisWindow.restype = (wintypes.HWND, wintypes.BOOL), None
        user.ClipCursor.argtypes = (ctypes.POINTER(wintypes.RECT),)
        user.mouse_event.argtypes, user.mouse_event.restype = (wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t), None

    def look(self) -> tuple[int | None, bool, tuple[int, int, int, int] | None]:
        """Окно игры, оно ли сейчас активно, и его место в физических пикселях."""
        hwnd = self._user.FindWindowW(None, TITLE)
        if not hwnd:
            return None, False, None
        if self._user.IsIconic(hwnd):
            return hwnd, False, None
        rect, origin = self._rect(), self._point(0, 0)
        self._user.GetClientRect(hwnd, self._byref(rect))
        self._user.ClientToScreen(hwnd, self._byref(origin))
        place = (origin.x, origin.y, rect.right, rect.bottom) if rect.right > 300 and rect.bottom > 200 else None
        return hwnd, self._user.GetForegroundWindow() == hwnd, place

    def focus(self, hwnd: int) -> None:
        self._user.SetForegroundWindow(hwnd)

    def take(self, hwnd: int) -> bool:
        """Отбирает мышь у игры: делает активным наше окно. True, если получилось.

        Windows не даёт фоновой программе выйти вперёд, пока последний ввод был не от неё. Поэтому сначала
        посылаем движение мыши на ноль точек: курсор стоит на месте, а разрешение появляется.
        Так же делает PowerToys. В саму игру ничего не отправляется: фокус она теряет, как при Alt+Tab.
        """
        user = self._user
        if user.GetForegroundWindow() != hwnd:
            user.mouse_event(0x0001, 0, 0, 0, 0)  # MOUSEEVENTF_MOVE
            user.SetForegroundWindow(hwnd)
        if user.GetForegroundWindow() != hwnd:
            user.SwitchToThisWindow(hwnd, True)
        if user.GetForegroundWindow() != hwnd:
            return False
        user.ClipCursor(None)  # игра запирает курсор в своём окне
        return True


def to_logical(place: tuple[int, int, int, int], screens: list[tuple[QRect, float]]) -> QRect | None:
    """Физические пиксели -> логические. Начало экрана Qt оставляет физическим, масштабирует только размер."""
    x, y, width, height = place
    middle = QPoint(x + width // 2, y + height // 2)
    for area, ratio in screens:
        physical = QRect(area.topLeft(), (area.size().toSizeF() * ratio).toSize())
        if physical.contains(middle):
            return QRect(area.x() + round((x - area.x()) / ratio), area.y() + round((y - area.y()) / ratio),
                         round(width / ratio), round(height / ratio))
    return None


class GameWindow(QObject):
    changed = pyqtSignal()

    def __init__(self, parent: QObject | None = None, system=None):
        super().__init__(parent)
        self._system = system or (_Windows() if sys.platform == "win32" else None)
        self._hwnd: int | None = None
        self.found = self.active = False
        self._area: QRect | None = None
        if self._system:
            timer = QTimer(self, interval=400)
            timer.timeout.connect(self.poll)
            timer.start()
            self.poll()

    @property
    def area(self) -> QRect:
        return self._area or QGuiApplication.primaryScreen().geometry()

    def poll(self) -> None:
        before = self.found, self.active, self._area
        self._hwnd, self.active, place = self._system.look()
        self.found = self._hwnd is not None
        if place:
            self._area = to_logical(place, [(s.geometry(), s.devicePixelRatio()) for s in QGuiApplication.screens()])
        elif not self.found:
            self._area = None
        if before != (self.found, self.active, self._area):
            self.changed.emit()

    def take_focus(self, hwnd: int) -> bool:
        return self._system is None or self._system.take(hwnd)

    def focus(self) -> None:
        """Вернуться в игру после меню."""
        if self._system and self._hwnd:
            self._system.focus(self._hwnd)
