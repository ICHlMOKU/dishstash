"""Food names that come out wrong when a video's talk is written down, or that cooks say as a joke: "wash your sister
sauce" is Worcestershire sauce. Put right before anyone reads the recipe, with or without an AI, so the ingredients, the
steps and the grocery list all have the name it has in a shop."""

from __future__ import annotations

import re

_SAID = [
    # wash your sister, what's this here, what's-dis-here, worst-your-sister, wooster, worchestershire, woostershire …
    (r"(?:wash|wush|worst|worse|was|what'?s|who'?s|worsh)(?:[\s-]+|(?=ya|yer))(?:your|you're|yo|ya|yer|this|dis|the|a|her|here)[\s-]*"
     r"(?:sister'?s?|sista'?s?|sir|shire|here|hear|cester|chester|there)", "sauce", "Worcestershire"),
    (r"(?:wors?t?e?r?|wor|woo|wu|wur)(?:ce|che|se|ste|sche|chi|ces|ches)?s?(?:ter|tor|er)?[\s-]?(?:shire?|sher|shear|shir|sure)", "sauce", "Worcestershire"),
    (r"(?:wooster|worster|wuster|woosta|woostah)", "sauce", "Worcestershire"),
]
_RULES = [(re.compile(rf"(?<!\w){said}(?=\s+{after}\b)", re.IGNORECASE), right) for said, after, right in _SAID]


def put_right(text: str) -> str:
    for pattern, right in _RULES:
        text = pattern.sub(right, text)
    return text
