from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSlider, QVBoxLayout,
)

from ..config import Config
from .theme import POSITIONS


class SettingsDialog(QDialog):
    changed = pyqtSignal(dict)  # изменённые ключи секции overlay

    def __init__(self, config: Config, on_test: Callable, on_profile: Callable, on_reset: Callable):
        super().__init__(None)
        self._config = config
        self.setWindowTitle("CS2 Grind Overlay: настройки")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setMinimumWidth(440)
        cfg = config.section("overlay")
        form = QFormLayout()
        form.setVerticalSpacing(12)

        self.position = self._combo({**POSITIONS, "custom": "Своё место (перетаскиванием)"}, cfg["position"], "position")
        form.addRow("Положение панели", self.position)
        self.popup_position = self._combo(POSITIONS, cfg["popup_position"], "popup_position")
        form.addRow("Положение карточек", self.popup_position)
        form.addRow("Масштаб", self._slider(cfg["scale"], 60, 200, "scale"))
        form.addRow("Непрозрачность", self._slider(cfg["opacity"], 20, 100, "opacity"))
        form.addRow("Громкость", self._slider(cfg["volume"], 0, 100, "volume"))
        self.popups = self._check("Показывать карточки достижений", cfg["popups"], "popups")
        form.addRow("", self.popups)
        self.click_through = self._check("Пропускать клики в игру (F7)", cfg["click_through"], "click_through")
        form.addRow("", self.click_through)
        hint = QLabel("Чтобы перетащить панель мышью, снимите эту галочку.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray")
        form.addRow("", hint)

        self.log_path = QLineEdit(config.section("log")["path"])
        self.log_path.setPlaceholderText("Определяется автоматически")
        self.log_path.editingFinished.connect(self._save_log_path)
        browse = QPushButton("Обзор")
        browse.setAutoDefault(False)
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.log_path)
        row.addWidget(browse)
        form.addRow("console.log", row)

        buttons = QHBoxLayout()
        for title, action in (("Пробная карточка", on_test), ("Открыть профиль", on_profile)):
            button = QPushButton(title)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, fn=action: fn())
            buttons.addWidget(button)
        buttons.addStretch()
        reset = QPushButton("Сбросить прогресс")
        reset.setAutoDefault(False)
        reset.setStyleSheet("color: #d64545")
        reset.clicked.connect(lambda: self._confirm_reset(on_reset))
        buttons.addWidget(reset)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(20)
        layout.addLayout(form)
        layout.addLayout(buttons)

    def _combo(self, options: dict[str, str], value: str, key: str) -> QComboBox:
        box = QComboBox()
        for option, label in options.items():
            box.addItem(label, option)
        box.setCurrentIndex(max(0, box.findData(value)))
        box.currentIndexChanged.connect(lambda: self.changed.emit({key: box.currentData()}))
        return box

    def _slider(self, value: float, low: int, high: int, key: str) -> QHBoxLayout:
        slider, label = QSlider(Qt.Orientation.Horizontal), QLabel(f"{round(value * 100)}%")
        slider.setRange(low, high)
        slider.setValue(round(value * 100))
        label.setMinimumWidth(42)
        slider.valueChanged.connect(lambda v: (label.setText(f"{v}%"), self.changed.emit({key: v / 100})))
        row = QHBoxLayout()
        row.addWidget(slider)
        row.addWidget(label)
        return row

    def _check(self, label: str, value: bool, key: str) -> QCheckBox:
        box = QCheckBox(label)
        box.setChecked(value)
        box.toggled.connect(lambda on: self.changed.emit({key: on}))
        return box

    def sync(self) -> None:
        """Подхватывает изменения, сделанные горячей клавишей или перетаскиванием."""
        cfg = self._config.section("overlay")
        for widget in (self.click_through, self.position):
            widget.blockSignals(True)
        self.click_through.setChecked(cfg["click_through"])
        self.position.setCurrentIndex(max(0, self.position.findData(cfg["position"])))
        for widget in (self.click_through, self.position):
            widget.blockSignals(False)

    def _save_log_path(self) -> None:
        self._config.update("log", path=self.log_path.text().strip().strip('"'))

    def _browse(self) -> None:
        current = self.log_path.text()
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите console.log", str(Path(current).parent) if current else "", "Лог (*.log);;Все файлы (*)"
        )
        if path:
            self.log_path.setText(path)
            self._save_log_path()

    def _confirm_reset(self, on_reset: Callable) -> None:
        answer = QMessageBox.warning(
            self, "Сбросить прогресс?",
            "Баланс, достижения, статистика и история будут удалены. Отменить это нельзя.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            on_reset()
