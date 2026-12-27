"""Writes app/web/logic/data.js: the word lists the web page shares with the phone app, taken from the app's own files,
so both read ingredients the same way. Run it after changing one of those lists; a test fails when it's out of date.

    python server/tools/build_web_data.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UTIL = ROOT / "app" / "lib" / "util"
OUT = ROOT / "server" / "app" / "web" / "logic" / "data.js"

_TEXT = r"""'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)\""""


def _texts(code: str) -> list[str]:
    return [(a or b).replace("\\'", "'").replace("\\u200c", "\u200c") for a, b in re.findall(_TEXT, code)]


def _block(file: str, start: str, end: str) -> str:
    code = (UTIL / file).read_text(encoding="utf-8")
    at = code.index(start) + len(start)
    return re.sub(r"(?m)//.*$", "", code[at:code.index(end, at)])


def _pairs(file: str, start: str) -> dict:
    words = _texts(_block(file, start, "\n};"))
    return dict(zip(words[::2], words[1::2]))


def data() -> dict:
    foods = [[name, float(weight), bool(liquid)] for name, weight, liquid in
             re.findall(r"\('([^']+)', _Food\(([\d.]+)(, liquid: true)?\)\)", _block("units.dart", "const _foods = ", "\n];"))]
    icons = []
    for name, words in re.findall(r"\('(\w+)', \[(.*?)\]\)", _block("ingredient_icons.dart", "_icons = [", "\n];"), re.S):
        icons.append([name, _texts(words)])
    warnings = dict(re.findall(r"'(\w+)': (_labels|'(?:[^'\\]|\\.)*')", _block("diets.dart", "const dietWarnings = {", "\n};")))
    code = (UTIL / "diets.dart").read_text(encoding="utf-8")
    labels = _texts(code[code.index("const _labels = "):code.index(";", code.index("const _labels = "))])[0]
    return {
        "UNIT_WORDS": _pairs("ingredients.dart", "const _unitWords = <String, String>{"),
        "PLURAL": _pairs("ingredients.dart", "const _plural = {"),
        "FOODS": foods,
        "INGREDIENT_ICONS": icons,
        "EASTERN_UNITS": _pairs("eastern_amounts.dart", "const _units = <String, String>{"),
        "CATEGORIES": _pairs("categories.dart", "const categoryNames = {"),
        "DIETS": _pairs("diets.dart", "const dietNames = {"),
        "DIET_MEANINGS": _pairs("diets.dart", "const dietMeanings = {"),
        "DIET_WARNINGS": {name: labels if text == "_labels" else _texts(text)[0] for name, text in warnings.items()},
    }


def text() -> str:
    lines = ["// Made by server/tools/build_web_data.py from the phone app's own lists. Don't change it here."]
    for name, value in data().items():
        lines.append(f"export const {name} = {json.dumps(value, ensure_ascii=False)};")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    OUT.write_text(text(), encoding="utf-8")
    print(f"{OUT} written")
