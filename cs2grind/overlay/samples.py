"""Образцы для страницы «Вид»."""
from __future__ import annotations

import math

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PyQt6.QtGui import QImage, QPainter

from ..debug import preview
from .blocks import block_image
from .paint_card import CardPainter, card_size, make_shards
from .paint_hud import HudPainter
from .theme import load_fonts

STATE = {
    "balance": 12480, "stats": {"win_streak": 3},
    "session": {"kills": 17, "deaths": 9, "headshots": 8, "streak": 6, "credits": 1240},
    "mission": {"title": "Сделать 2 убийства", "progress": 1, "target": 2, "scope_label": "за раунд", "reward": 60},
    "nearest": {"icon": "death-skull", "title": "Охотник", "value": 640, "target": 1000, "progress": 0.64},
}
RATIO, PAD = 2, 48  # двойная плотность, поля под осколки


def render(job: dict) -> bytes:
    load_fonts()
    if job["kind"] == "block":
        return png(block_image(job["block"], RATIO))
    if job["kind"] == "hud":
        hud = HudPainter(job["look"]["hud"], STATE)
        size, pad = hud.size, 0
    else:
        look = job["look"]["cards"]
        size, pad = card_size(look), PAD
    image = QImage(math.ceil((size.width() + 2 * pad) * RATIO), math.ceil((size.height() + 2 * pad) * RATIO), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.scale(RATIO, RATIO)
    if job["kind"] == "hud":
        hud.paint(p, STATE["balance"], (40, "Хедшот", 0.4) if job["credit"] else None)
    else:
        card = {**preview(job["style"]), "reward": 2500}
        CardPainter(p, look, card, job["age"], 20).paint(QRectF(QPointF(pad, pad), size), make_shards(look, card["style"]))
    p.end()
    return png(image)


def png(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())
