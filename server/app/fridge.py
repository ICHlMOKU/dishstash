"""What can I cook? Matches what someone has at home against their saved recipes, without an AI.

A recipe line and a thing at home match when they are the same food: "chicken" matches "800g chicken breast, cubed"
and "onions" matches "1 large onion, grated", but "tomatoes" isn't "tomato paste" and "butter" isn't "peanut butter".
English and Persian match each other through a table of common foods, and a line's food name from the nutrition
estimate (always English) helps with every other language.
"""

from __future__ import annotations

import json
import re

from .ingredients import to_grocery

# Arabic letter forms that Persian text also uses, and the zero-width joiner inside Persian words.
_SAME_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "\u200c": " "})

# A word that makes it another food: tomato paste isn't tomatoes, rice vinegar isn't rice. A line with one of these
# only matches something at home that has it too.
_OTHER_FOOD = {
    "stock", "broth", "sauce", "powder", "oil", "paste", "vinegar", "flour", "milk", "cream", "juice", "syrup", "jam",
    "bouillon", "cube", "noodle", "cake", "bread", "butter", "cheese", "yoghurt", "yogurt", "seed", "extract", "wine",
    "soup", "chip", "starch", "essence", "puree", "sugar",
    "رب", "پودر", "روغن", "سرکه", "آرد", "شیر", "سس", "عصاره", "پنیر", "خامه", "شربت",
}

# Persian → English for the foods home cooks use most, both ways.
_PERSIAN = {
    "مرغ": "chicken", "سینه مرغ": "chicken breast", "ران مرغ": "chicken thigh", "گوشت": "meat", "گوشت چرخ کرده": "ground beef",
    "گوشت گوسفندی": "lamb", "گوشت گوساله": "beef", "ماهی": "fish", "میگو": "prawn", "تن ماهی": "tuna", "تخم مرغ": "egg",
    "برنج": "rice", "سیب زمینی": "potato", "پیاز": "onion", "پیازچه": "spring onion", "سیر": "garlic", "گوجه": "tomato",
    "گوجه فرنگی": "tomato", "رب گوجه": "tomato paste", "رب گوجه فرنگی": "tomato paste", "رب انار": "pomegranate molasses",
    "خیار": "cucumber", "هویج": "carrot", "بادمجان": "eggplant", "کدو": "zucchini", "کدو سبز": "zucchini",
    "فلفل دلمه ای": "capsicum", "فلفل دلمه": "capsicum", "قارچ": "mushroom", "اسفناج": "spinach", "کاهو": "lettuce",
    "کلم": "cabbage", "گل کلم": "cauliflower", "بروکلی": "broccoli", "کرفس": "celery", "ذرت": "corn", "نخود فرنگی": "pea",
    "لوبیا سبز": "green bean", "لوبیا قرمز": "kidney bean", "لوبیا چیتی": "pinto bean", "نخود": "chickpea", "عدس": "lentil",
    "لپه": "split pea", "باقالی": "broad bean", "باقلا": "broad bean", "ماست": "yoghurt", "شیر": "milk", "کره": "butter",
    "پنیر": "cheese", "خامه": "cream", "کشک": "kashk", "دوغ": "doogh", "آرد": "flour", "نان": "bread", "شکر": "sugar",
    "عسل": "honey", "روغن زیتون": "olive oil", "لیمو": "lemon", "لیمو ترش": "lime", "آبلیمو": "lemon juice",
    "آب لیمو": "lemon juice", "لیمو عمانی": "dried lime", "جعفری": "parsley", "گشنیز": "coriander", "شوید": "dill",
    "نعناع": "mint", "ریحان": "basil", "شنبلیله": "fenugreek", "تره": "leek", "زعفران": "saffron", "زردچوبه": "turmeric",
    "دارچین": "cinnamon", "زیره": "cumin", "هل": "cardamom", "زنجبیل": "ginger", "سماق": "sumac", "پاپریکا": "paprika",
    "گردو": "walnut", "بادام": "almond", "پسته": "pistachio", "کشمش": "raisin", "زرشک": "barberry", "خرما": "date",
    "ماکارونی": "pasta", "اسپاگتی": "spaghetti", "رشته": "noodle", "سوسیس": "sausage", "سیب": "apple", "موز": "banana",
    "زبان": "tongue", "کلم بروکلی": "broccoli", "سس سویا": "soy sauce", "سس مایونز": "mayonnaise", "خمیر مایه": "yeast",
    "بیکینگ پودر": "baking powder", "وانیل": "vanilla", "شکلات": "chocolate", "سرکه": "vinegar", "خردل": "mustard",
}

# The same food under two names (Australia, US, UK).
_SAME_FOOD = {
    "shrimp": "prawn", "zucchini": "zucchini", "courgette": "zucchini", "aubergine": "eggplant", "bell pepper": "capsicum",
    "cilantro": "coriander", "scallion": "spring onion", "green onion": "spring onion", "yogurt": "yoghurt",
    "garbanzo bean": "chickpea", "minced beef": "ground beef", "beef mince": "ground beef", "mince": "ground beef",
    "hamburger": "ground beef", "fava bean": "broad bean", "ketchup": "tomato sauce", "corn flour": "cornstarch",
    "cornflour": "cornstarch", "arugula": "rocket", "snow pea": "snow pea", "maize": "corn", "veal": "beef",
}

# Nearly every kitchen has these, so they never count as missing.
_STAPLES = {
    "salt", "pepper", "black pepper", "water", "hot water", "cold water", "warm water", "boiling water", "ice", "oil", "vegetable oil",
    "cooking oil", "olive oil", "sea salt", "salt and pepper", "salt and black pepper", "kosher salt", "white pepper",
    "sunflower oil", "canola oil", "ice water", "salt pepper",
    "نمک", "فلفل", "فلفل سیاه", "نمک و فلفل", "آب", "آب جوش", "آب سرد", "آب گرم", "روغن", "روغن مایع", "یخ", "روغن زیتون",
}


def _one(word: str) -> str:
    if not word.isascii():
        return word
    if len(word) > 5 and word.endswith("oes"):
        return word[:-2]
    if len(word) > 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("es") and word[-3] in "sxz":
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _plain(text: str) -> str:
    """Lower case, one form of each letter, singular words, nothing in brackets, no amounts."""
    text = re.sub(r"\([^)]*\)", " ", text.lower().translate(_SAME_LETTERS))
    words = re.findall(r"[^\W\d_]+", text)
    return " ".join(_one(w) for w in words)


def _has(text: str, phrase: str) -> bool:
    return f" {phrase} " in f" {text} "


def _names(text: str) -> set[str]:
    """Every name a food goes by here: as written, in English when it's Persian, and its usual name."""
    plain = _plain(text)
    if not plain:
        return set()
    names = {plain}
    if not plain.isascii():
        # the longest Persian food in the line wins: "رب گوجه فرنگی" is tomato paste, not tomatoes
        for persian in sorted(_PERSIAN, key=len, reverse=True):
            if _has(plain, persian):
                names.add(_PERSIAN[persian])
                break
    for name in list(names):
        for other, usual in _SAME_FOOD.items():
            if _has(name, other):
                names.add(f" {name} ".replace(f" {other} ", f" {usual} ").strip())
    return names


def _match(have: str, line: str) -> bool:
    if have == line:
        return True
    if not _has(line, have):
        # every word of what they have, in any order: "breast chicken" is "chicken breast"
        wanted, found = set(have.split()), set(line.split())
        if len(wanted) < 2 or not wanted <= found:
            return False
    extra = set(line.split()) - set(have.split())
    if extra & _OTHER_FOOD:
        return False
    # "butter" at home isn't the butter in "peanut butter", nor "milk" the one in "coconut milk"
    if have in _OTHER_FOOD and extra & {"peanut", "almond", "coconut", "oat", "soy", "cashew", "sour", "ice", "sesame", "rice"}:
        return False
    return True


names = _names  # also for planning a week (weekplan.py) and what's always at home (pantry.py)
plain = _plain


def staple(text: str) -> bool:
    return _plain(text) in _STAPLES


def split(have: list[str]) -> list[str]:
    """What was typed, as separate foods: "chicken, rice and onions" is three."""
    out = []
    for item in have:
        for part in re.split(r"[,،;\n]|\s+and\s+|\s+&\s+", str(item)):
            part = part.strip()
            if part and part.lower() not in (p.lower() for p in out):
                out.append(part[:60])
    return out[:60]


def cookable(rows, have: list[str], always=staple) -> list[dict]:
    """The recipes that use something at home, fewest missing ingredients first. What is [always] at home isn't counted."""
    at_home = [names for names in (_names(item) for item in split(have)) if names]
    if not at_home:
        return []
    found = []
    for row in rows:
        lines = json.loads(row["ingredients"] or "[]")
        try:
            estimate = json.loads(row["nutrition_estimate"]) if row["nutrition_estimate"] else {}
        except ValueError:
            estimate = {}
        # "Chicken, broilers or fryers, breast, meat only, raw" → its first words say which food it is
        foods = {i.get("text"): str(i.get("food") or "").split(",")[0] for i in (estimate or {}).get("items") or []}
        have_it, missing, missing_indexes, counted = 0, [], [], 0
        for index, line in enumerate(lines):
            text = line.get("text", "")
            name = to_grocery(text).name or text
            if always(name):
                continue
            counted += 1
            names = _names(name)
            if not name.isascii() and foods.get(text):
                names |= _names(foods[text])
            if any(_match(h, n) for item in at_home for h in item for n in names):
                have_it += 1
            else:
                missing.append(name)
                missing_indexes.append(index)
        if have_it:
            found.append({"row": row, "have": have_it, "total": counted, "missing": missing, "missing_indexes": missing_indexes})
    found.sort(key=lambda f: (len(f["missing"]), -f["have"], f["row"]["title"].lower()))
    return found
