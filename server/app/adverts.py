"""Tells the recipe in a post from the advert under it.

Seen 2026-12-27: a chicken skewers reel had its recipe on the screen, and a cookbook advert in its description
("Inside you'll get: 50 recipes made for two, easy one-skillet meals, simple desserts..."). The advert was saved as the
ingredients.
"""

from __future__ import annotations

import re

from . import diets

# What a cookbook, course or app has in it. No ingredient is written with these words.
_SOLD = re.compile(
    r"\b(?:recipes|cook ?books?|recipe books?|e-?books?|pdf|meal[- ]?(?:plans?|planning|prep guides?)|shopping (?:lists?|guides?)|grocery lists?"
    r"|reference pages?|(?:printable|bonus) pages?|newsletter|subscri\w+|discount|promo code|free shipping|pre-?orders?|giveaway|link in (?:my )?bio"
    r"|recetas|recettes|rezepte|ricette|receitas|tarifler)\b|کتاب آشپزی|دستور پخت‌?ها|لینک در بیو|کد تخفیف|وصفات",
    re.IGNORECASE,
)


def is_food(line: str) -> bool:
    return diets.what_is(line) is not None


def lists_food(lines: list[str]) -> bool:
    """At least two of these lines, and half of them, are foods the server knows (in English or Persian)."""
    known = sum(1 for line in lines if is_food(line) and not _SOLD.search(line))
    return known >= 2 and known * 2 >= len(lines)


_AMOUNT = re.compile(r"\s*[\d۰-۹٠-٩½¼¾⅓⅔]")
_RECIPES = re.compile(r"\brecipes\b", re.IGNORECASE)


def without(ingredients: list[dict]) -> list[dict]:
    """The ingredients without the lines of an advert: those that sell something and, under the same heading, whatever
    isn't a food or an amount of something."""
    sold = {item.get("group") for item in ingredients if _SOLD.search(item["text"])}

    def stays(item: dict) -> bool:
        line, group = item["text"], item.get("group")
        if _SOLD.search(line):  # "2 cups flour (link in bio)" is still flour
            return bool(is_food(line) and _AMOUNT.match(line) and not _RECIPES.search(line))
        if group not in sold or is_food(line) or _AMOUNT.match(line):
            return True
        return lists_food([other["text"] for other in ingredients if other.get("group") == group])

    return [item for item in ingredients if stays(item)]
