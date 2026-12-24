"""Генерирует звуки в /sounds. Замените любой WAV своим с тем же именем."""
import math
import struct
import wave
from pathlib import Path

RATE = 22050
OUT = Path(__file__).resolve().parents[1] / "sounds"

# имя: [(частота, начало, длительность)]
SOUNDS = {
    "credit": [(1320, 0, .09), (1760, .05, .12)],
    "mission": [(740, 0, .16), (740, .14, .16), (1109, .28, .4)],
    "mission_done": [(659, 0, .2), (880, .1, .2), (1175, .2, .25), (1760, .32, .7)],
    "tier": [(523, 0, .2), (659, .1, .2), (784, .2, .4)],
    "common": [(660, 0, .25)],
    "rare": [(587, 0, .2), (880, .12, .4)],
    "epic": [(440, 0, .3), (554, .1, .3), (659, .2, .3), (880, .3, .6)],
    "legendary": [(392, 0, .5), (494, .12, .5), (587, .24, .5), (784, .36, .9), (988, .36, .9)],
    "mythic": [(110, 0, 1.6), (220, 0, 1.4), (440, .15, .6), (554, .3, .6), (659, .45, .6),
               (880, .6, 1.2), (1109, .75, 1.0), (1319, .9, .9)],
    # колёса поверх игры
    "tick": [(1500, 0, .03)],
    "spin": [(110, 0, .3), (165, .08, .3), (247, .16, .35)],
    "land": [(150, 0, .3), (900, 0, .12)],
    "lose": [(240, 0, .25), (160, .14, .4)],
    "win": [(523, 0, .4), (659, .08, .4), (784, .16, .4), (1047, .24, .6)],
    "jackpot": [(98, 0, 1.2), (392, 0, .9), (523, .1, .9), (659, .2, .9), (784, .3, .9), (1047, .4, 1.1), (1319, .5, 1.2),
                (2093, .8, .2), (2637, .9, .2), (2349, 1.0, .2), (3136, 1.1, .4)],
}


def render(notes):
    total = max(start + length for _, start, length in notes)
    samples = [0.0] * int(total * RATE)
    for freq, start, length in notes:
        first, count = int(start * RATE), int(length * RATE)
        for i in range(min(count, len(samples) - first)):
            t = i / RATE
            envelope = min(1, t / .008) * math.exp(-4 * t / length) * min(1, (count - i) / (RATE * .01))
            tone = math.sin(2 * math.pi * freq * t) + .3 * math.sin(4 * math.pi * freq * t)
            tone += .25 * math.sin(2 * math.pi * freq * 2.76 * t) * math.exp(-9 * t / length)  # металлический призвук
            samples[first + i] += tone * envelope
    peak = max(map(abs, samples)) or 1
    return b"".join(struct.pack("<h", int(s / peak * 22000)) for s in samples)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, notes in SOUNDS.items():
        with wave.open(str(OUT / f"{name}.wav"), "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(RATE)
            file.writeframes(render(notes))
