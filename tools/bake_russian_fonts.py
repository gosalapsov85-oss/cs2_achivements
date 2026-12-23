"""Делает русские формы букв основными в web/fonts.

У Sofia Sans по умолчанию болгарская кириллица, а русская включается по языку текста.
Qt язык шрифту не передаёт, поэтому замены переносятся прямо в таблицу символов.
Нужен пакет fonttools; повторный запуск ничего не меняет.
"""
from pathlib import Path

from fontTools.ttLib import TTFont

FONTS = Path(__file__).resolve().parents[1] / "cs2grind" / "web" / "fonts"


def russian_forms(font: TTFont) -> dict[str, str]:
    gsub, swaps = font["GSUB"].table, {}
    for script in gsub.ScriptList.ScriptRecord:
        for lang in script.Script.LangSysRecord:
            if script.ScriptTag != "cyrl" or lang.LangSysTag.strip() != "RUS":
                continue
            for index in lang.LangSys.FeatureIndex:
                feature = gsub.FeatureList.FeatureRecord[index]
                if feature.FeatureTag != "locl":
                    continue
                for lookup in feature.Feature.LookupListIndex:
                    for table in gsub.LookupList.Lookup[lookup].SubTable:
                        swaps.update(getattr(getattr(table, "ExtSubTable", table), "mapping", {}))
    return swaps


for path in FONTS.glob("*.ttf"):
    font = TTFont(path)
    swaps = russian_forms(font)
    changed = 0
    for table in font["cmap"].tables:
        for code, glyph in table.cmap.items():
            if glyph in swaps:
                table.cmap[code] = swaps[glyph]
                changed += 1
    if changed:
        font.save(path)
    print(path.name, len(swaps), changed)
