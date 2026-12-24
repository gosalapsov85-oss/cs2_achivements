"""Собирает библиотеку sounds/ из записанных звуков CC0. Нужны soundfile и numpy, источники берёт gh.

Синтезированных звуков здесь нет намеренно. Все файлы: моно, 16 бит (QSoundEffect читает только wav),
без тишины по краям и с выровненной громкостью, чтобы при смене звука не приходилось крутить ручку.
"""
import csv
import io
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import soundfile as sf

REPO = "repos/Robj1925/free-sfx-library/contents/"
OUT = Path(__file__).resolve().parents[1] / "sounds"
LONGEST = 3.6
RPG, CASINO, IMPACT = "kenney_rpgaudio/Audio/", "kenney_casinoaudio/Audio/", "kenney_impactsounds/Audio/"
MALE, FEMALE, FIGHT = "kenney_voiceoverpack/Male/", "kenney_voiceoverpack/Female/", "kenney_voiceoverfighter/Audio/"
WAR, CC, WM = "warfork-cc0/sounds/", "100-CC0-SFX/", "100-CC0-wood-metal-SFX/"
SHOP, KNIFE, JINGLE = "BB_Retail Therapy Sample Pack/", "Micro Pack - Kitchen Knives/", "kenney_musicjingles/Audio/"
RP, BANG, FALL, ORCH = "80-CC0-RPG-SFX/", "25-CC0-bang-sfx/", "75-cc0-breaking-falling-hit-sfx/", "stargate-sample-pack/"

# группа -> (id, название, начало пути, окончания). Несколько окончаний — варианты одного звука.
LIBRARY = {
    "Монеты и фишки": [
        ("coins", "Горсть монет", RPG + "handleCoins", ["", "2"]), ("purse", "Монеты в кошель", RP + "item_coins_0", "1234"),
        ("chip", "Фишка на стол", CASINO + "chipLay", "123"), ("chips", "Фишки стукнулись", CASINO + "chipsCollide", "1234"),
        ("chipstack", "Стопка фишек", CASINO + "chipsStack", "1346"), ("chiphand", "Фишки в руке", CASINO + "chipsHandle", "156"),
        ("coinshake", "Мешок монет", ORCH + "~coinshake", "12"), ("gem", "Камень в руке", RP + "item_gem_0", "1234"),
    ],
    "Карты и кости": [
        ("card", "Карта легла", CASINO + "cardPlace", "124"), ("cardslide", "Карта по сукну", CASINO + "cardSlide", "1358"),
        ("shuffle", "Тасовка колоды", CASINO + "cardShuffle", [""]), ("fan", "Веер карт", CASINO + "cardFan", "12"),
        ("pack", "Вскрыли колоду", CASINO + "cardOpenPackage", "12"), ("dice", "Бросок костей", CASINO + "diceThrow", "123"),
        ("dieshake", "Кости в ладони", CASINO + "dieShuffle", "12"),
    ],
    "Металл и оружие": [
        ("latch", "Затвор", RPG + "metalLatch", [""]), ("bolt", "Щелчок металла", RPG + "metalClick", [""]),
        ("draw", "Достали нож", RPG + "drawKnife", "123"), ("slice", "Удар ножом", RPG + "knifeSlice", ["", "2"]),
        ("unsheath", "Нож из ножен", KNIFE + "Big Knife - Unsheath ", "12"), ("sword", "Клинок", ORCH + "~sword", [""]),
        ("shot", "Выстрел", BANG + "shot_0", "123"), ("cannon", "Пушка", BANG + "cannon_0", "124"),
        ("anvil", "Наковальня", ORCH + "~jewelers_anvil", [""]), ("chain", "Цепь", RP + "chain_0", "123"),
        ("chaindrop", "Цепь упала", ORCH + "~chain_drop", [""]), ("shells", "Железо посыпалось", FALL + "bfh1_metal_falling_0", "123"),
        ("plate", "Попадание в броню", IMPACT + "impactPlate_heavy_00", "024"), ("dink", "Звонкий металл", IMPACT + "impactMetal_light_00", "0123"),
        ("tin", "Консервная банка", IMPACT + "impactTin_medium_00", "03"),
    ],
    "Удары": [
        ("punch", "Удар", IMPACT + "impactPunch_heavy_00", "0123"), ("body", "Глухой удар", IMPACT + "impactSoft_heavy_00", "02"),
        ("wood", "По дереву", IMPACT + "impactWood_heavy_00", "03"), ("mining", "Кирка", IMPACT + "impactMining_00", "02"),
        ("drum", "Барабан", ORCH + "~medieval_drum_2", "04"), ("timpani", "Литавра", ORCH + "~573256__sorinious-genious__timpani-rimshot-4", [""]),
        ("crash", "Тарелка", ORCH + "~261413__veiler__crash", [""]),
    ],
    "Звон и стекло": [
        ("bell", "Колокол", IMPACT + "impactBell_heavy_00", "0123"), ("handbell", "Колокольчик", CC + "bell_0", "123"),
        ("gong", "Гонг", CC + "gong_0", "12"), ("toaster", "Тостер", SHOP + "Toaster ", "12"),
        ("ting", "Ложка о бокал", SHOP + "Silverware Ting ", "123"), ("bowl", "Керамическая чаша", SHOP + "Ceramic Bowl ", "34"),
        ("glass", "Стекло", IMPACT + "impactGlass_light_00", "023"), ("shatter", "Стекло вдребезги", FALL + "bfh1_glass_breaking_0", "136"),
    ],
    "Щелчки": [
        ("wheel", "Трещотка", SHOP + "Rattle ", "13"), ("switch", "Тумблер", CC + "switch_0", "12"),
        ("click", "Кнопка", "kenney_uiaudio/Audio/click", "135"), ("mouse", "Мышка", "kenney_uiaudio/Audio/mouseclick", "1"),
        ("tap", "Стук по дереву", IMPACT + "impactWood_light_00", "024"), ("tick", "Лёгкий тик", IMPACT + "impactGeneric_light_00", "024"),
        ("button", "Кнопка с ходом", "metal_interactions/metal_button_press", "12"), ("pen", "Карандаш", "bb - Books Paper Writing (Jan 2021)/Mech Pencil Click ", "12"),
        ("keys", "Связка ключей", WM + "keys_0", "136"), ("lock", "Замок открылся", WM + "lock_open_01", [""]),
    ],
    "Кейс и движение": [
        ("crate", "Крышка ящика", CC + "wooded_box_open", [""]), ("door", "Дверь", RPG + "doorOpen_", "12"), ("slam", "Хлопок дверью", RPG + "doorClose_", "13"),
        ("caster", "Ролики", SHOP + "Plastic Caster ", "13"), ("swish", "Взмах", "Micro Pack - Organic Wooshes/Classic Swish ", "13"),
        ("spring", "Пружина", CC + "spring_0", "136"), ("book", "Страница", RPG + "bookFlip", "13"), ("cloth", "Рюкзак", RPG + "beltHandle", "12"),
    ],
    "Взрывы": [
        ("boom", "Взрыв", WAR + "~gren_strong_explosion", "12"), ("rocket", "Ракета", WAR + "~rocket_strong_explosion", [""]),
        ("bang", "Хлопок", BANG + "bang_0", "1469"), ("firework", "Салют", BANG + "fw_0", "134"),
        ("thunder", "Гром", ORCH + "~thunder", [""]), ("rock", "Камни посыпались", FALL + "bfh1_rock_falling_0", "15"),
    ],
    "Музыка: стальной барабан": [("steel", "Стальной барабан", JINGLE + "Steel jingles/jingles_STEEL", ["00", "02", "04", "07", "10", "12", "15", "16"])],
    "Музыка: струны": [("pizzi", "Пиццикато", JINGLE + "Pizzicato jingles/jingles_PIZZI", ["00", "01", "03", "05", "07", "10", "12", "16"])],
    "Музыка: саксофон": [("sax", "Саксофон", JINGLE + "Sax jingles/jingles_SAX", ["00", "02", "05", "07", "10", "13", "15", "16"])],
    "Музыка: оркестровый удар": [("hit", "Удар оркестра", JINGLE + "Hit jingles/jingles_HIT", ["00", "03", "05", "08", "11", "16"]), ("fanfare", "Фанфары", SHOP + "Fanfare", [""])],
    "Голос": [
        ("say_planted", "«Bomb planted»", WAR + "announcer/bomb/offense/planted", [""]), ("say_defused", "«Bomb defused»", WAR + "announcer/bomb/defense/defused", [""]),
        ("say_go", "«Go go go»", MALE + "war_go_go_go", [""]), ("say_fire", "«Fire in the hole»", MALE + "war_fire_in_the_hole", [""]),
        ("say_target", "«Target destroyed»", MALE + "war_target_destroyed", [""]), ("say_done", "«Mission completed»", MALE + "mission_completed", [""]),
        ("say_done_f", "«Mission completed», женский", FEMALE + "mission_completed", [""]), ("say_congrats", "«Congratulations»", MALE + "congratulations", [""]),
        ("say_congrats_f", "«Congratulations», женский", FEMALE + "congratulations", [""]), ("say_level", "«Level up»", MALE + "level_up", [""]),
        ("say_win", "«You win»", FIGHT + "you_win", [""]), ("say_lose", "«You lose»", FIGHT + "you_lose", [""]), ("say_loser", "«Loser»", FIGHT + "loser", [""]),
        ("say_flawless", "«Flawless victory»", FIGHT + "flawless_victory", [""]), ("say_multi", "«Multi kill»", FIGHT + "multi_kill", [""]),
        ("say_combo", "«Combo»", FIGHT + "combo", [""]), ("say_sudden", "«Sudden death»", FIGHT + "sudden_death", [""]),
        ("say_fight", "«Fight»", FIGHT + "fight", [""]), ("say_over", "«Game over»", MALE + "game_over", [""]), ("say_wrong", "«Wrong»", MALE + "wrong", [""]),
        ("say_diamond", "«Diamond»", WAR + "announcer/midair/diamond01", [""]), ("say_gold", "«Gold»", WAR + "announcer/midair/gold01", [""]),
        ("say_yeehaa", "«Yeehaa!»", WAR + "~yeehaa", [""]), ("say_boo", "Бууу", WAR + "~booo", [""]), ("say_laugh", "Смех", "Micro Pack - MadameBerry - Stream Noises/Madameberry - Laugh", [""]),
    ],
}


def fetch(path: str) -> bytes:
    return subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw", REPO + path.replace(" ", "%20")], check=True, capture_output=True).stdout


def find(rows: list[dict], start: str, end: str) -> str:
    """~ в пути значит «в любой вложенной папке». Каталог хранит повторы один раз, их прежние пути записаны рядом."""
    folder, name = start.split("~") if "~" in start else start.rsplit("/", 1)
    want = (name + end).lower().replace("_", "")
    for row in rows:
        for path in (row["path"], *(row["duplicates_removed"] or "").replace("|", ";").split(";")):
            home, _, file = path.strip().rpartition("/")
            if folder.rstrip("/") in home and file.rsplit(".", 1)[0].lower().replace("_", "") == want:
                return row["path"]
    raise SystemExit(f"Не найдено: {start}{end}")


def clean(raw: bytes) -> tuple[np.ndarray, int]:
    data, rate = sf.read(io.BytesIO(raw), always_2d=True)
    data = data.mean(axis=1)
    if rate > 48000:
        step = round(rate / 48000)
        data, rate = data[:len(data) // step * step].reshape(-1, step).mean(axis=1), rate // step
    loud = np.flatnonzero(np.abs(data) > np.abs(data).max() * 0.012)
    data = data[max(0, loud[0] - 60):loud[-1] + 900][:int(rate * LONGEST)]
    fade = min(len(data) // 4, int(rate * (0.5 if len(data) >= rate * LONGEST - 1 else 0.02)))
    data[-fade:] *= np.linspace(1, 0, fade)
    window = min(len(data), int(rate * 0.15))  # громкость меряем по самому громкому куску
    power = np.convolve(data ** 2, np.ones(window) / window, "valid").max() ** 0.5
    return np.clip(data * min(0.2 / power, 0.92 / np.abs(data).max()), -1, 1), rate


def main() -> None:
    catalog = list(csv.DictReader(io.StringIO(fetch("CATALOG.csv").decode())))
    jobs, groups = [], []
    for title, rows in LIBRARY.items():
        items = []
        for key, name, start, ends in rows:
            files = [f"{key}{number}" for number in range(1, len(ends) + 1)] if len(ends) > 1 else [key]
            items.append({"id": key, "name": name, "files": files})
            jobs += [(file, find(catalog, start, end)) for file, end in zip(files, ends)]
        groups.append({"title": title, "items": items})
    for old in OUT.glob("*.wav"):
        old.unlink()
    with ThreadPoolExecutor(8) as pool:
        for (file, _), raw in zip(jobs, pool.map(fetch, [path for _, path in jobs])):
            sf.write(OUT / f"{file}.wav", *clean(raw), subtype="PCM_16")
    (OUT / "sounds.json").write_text(json.dumps(groups, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    lines = [f"{file}.wav: {path.split('/', 1)[1]}" for file, path in jobs]
    (OUT / "SOURCES.txt").write_text(
        "Все звуки CC0 1.0 (общественное достояние), собраны из https://github.com/Robj1925/free-sfx-library\n"
        "Авторы: Kenney (kenney.nl), Ben Burnes, Team Forbidden (Warfork), rubberduck (OpenGameArt), Karoryfer Samples и авторы Freesound.\n"
        "Обрезаны, сведены в моно и выровнены по громкости скриптом tools/build_sounds.py.\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
    print(len(jobs), "звуков")


main()
