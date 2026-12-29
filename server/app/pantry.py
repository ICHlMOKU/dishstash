"""What someone always has at home: it stays off their grocery lists and never counts as missing.

Everyone starts with salt, pepper, oil and water, and changes the list as they like. It is stricter than "What can I
cook?" (fridge.py): there, having rice is enough for a recipe with jasmine rice; here, something wrongly left off the
shopping list is found out in the kitchen. So a food only counts when the words around it change nothing: "sugar"
covers "white sugar", not "brown sugar".
"""

from __future__ import annotations

import json

from . import db, fridge, shopping
from .ingredients import to_grocery

KEY = "app:pantry"
START = ["Salt", "Pepper", "Oil", "Water"]
MOST = 100

# The four everyone starts with stand for all their everyday kinds.
_KINDS = {
    "salt": {"salt", "sea salt", "kosher salt", "table salt", "salt and pepper", "salt pepper", "salt and black pepper", "نمک", "نمک و فلفل"},
    "pepper": {"pepper", "black pepper", "white pepper", "salt and pepper", "salt pepper", "salt and black pepper", "فلفل", "فلفل سیاه", "نمک و فلفل"},
    "oil": {"oil", "vegetable oil", "cooking oil", "olive oil", "sunflower oil", "canola oil", "روغن", "روغن مایع", "روغن زیتون"},
    "water": {"water", "hot water", "cold water", "warm water", "boiling water", "ice water", "ice", "آب", "آب جوش", "آب سرد", "آب گرم", "یخ"},
}
_MEANS = {"نمک": "salt", "فلفل": "pepper", "فلفل سیاه": "pepper", "روغن": "oil", "آب": "water", "black pepper": "pepper"}
# Words that leave a food what it is.
_SAME = set("fresh freshly cracked fine coarse flaky large small medium big dried ground chopped minced sliced crushed grated peeled unsalted salted plain all purpose white "
            "extra virgin light good quality organic clove head stick bunch leaf piece whole raw cooked cold warm soft softened melted room temperature "
            "long grain basmati for to taste and of the a some more optional serving garnish".split())


def get(user_id: int) -> list[str]:
    row = db.one("SELECT value FROM user_settings WHERE user_id = ? AND key = ?", (user_id, KEY))
    if row is None:
        return list(START)
    try:
        return [str(food) for food in json.loads(row["value"])]
    except (ValueError, TypeError):
        return list(START)


def put(user_id: int, foods: list) -> list[str]:
    kept: list[str] = []
    for food in fridge.split([str(f) for f in foods]):
        food = food[:1].upper() + food[1:]
        if food.lower() not in {k.lower() for k in kept}:
            kept.append(food)
    kept = kept[:MOST]
    db.execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?) ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value",
               (user_id, KEY, json.dumps(kept, ensure_ascii=False)))
    return kept


class Pantry:
    """One person's list, ready to be asked about many ingredients."""

    def __init__(self, foods: list[str]):
        self.kinds: set[str] = set()
        self.foods: list[set[str]] = []
        for food in foods:
            plain = fridge.plain(food)
            kind = _MEANS.get(plain, plain)
            if kind in _KINDS:
                self.kinds.add(kind)
            else:
                names = fridge.names(food) | fridge.names(shopping.shop_name(food))
                if names:
                    self.foods.append(names)

    def has(self, ingredient: str) -> bool:
        """[ingredient] is a food's name, or a whole line of a recipe."""
        name = to_grocery(ingredient).name or ingredient
        if not name.isascii():  # by its name on the list, which tells brown rice from rice
            name = shopping.shop_name(name)
        plain = fridge.plain(name)
        bare = " ".join(word for word in plain.split() if word not in _SAME)  # "freshly ground black pepper"
        parts = [kind for kind, names in _KINDS.items() if plain in names or bare in names]
        if parts:
            return all(kind in self.kinds for kind in parts)  # "salt and pepper" needs both
        names = fridge.names(name)
        return any(self._covers(have, line) for food in self.foods for have in food for line in names)

    @staticmethod
    def _covers(have: str, line: str) -> bool:
        wanted, found = set(have.split()), set(line.split())
        return have == line or (wanted <= found and found - wanted <= _SAME)


def of(user_id: int) -> Pantry:
    return Pantry(get(user_id))
