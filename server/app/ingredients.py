"""Ingredient helpers: read quantities, scale them, and sort items into shop aisles."""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

UNICODE_FRACTIONS = {
    "½": Fraction(1, 2),
    "⅓": Fraction(1, 3),
    "⅔": Fraction(2, 3),
    "¼": Fraction(1, 4),
    "¾": Fraction(3, 4),
    "⅕": Fraction(1, 5),
    "⅖": Fraction(2, 5),
    "⅗": Fraction(3, 5),
    "⅘": Fraction(4, 5),
    "⅙": Fraction(1, 6),
    "⅚": Fraction(5, 6),
    "⅛": Fraction(1, 8),
    "⅜": Fraction(3, 8),
    "⅝": Fraction(5, 8),
    "⅞": Fraction(7, 8),
}

# canonical unit -> spellings that mean it
UNIT_SPELLINGS = {
    # Persian captions shorten the spoons: ق‌چ (or ق چ) is a teaspoon, ق‌غ (or ق غ) a tablespoon.
    "tsp": ["teaspoons", "teaspoon", "tsps", "tsp", "t", "قاشق چای‌خوری", "قاشق چایخوری", "قاشق چای خوری",
            "ق‌چ", "ق چ", "قچ", "ق.چ", "cucharaditas", "cucharadita", "cdtas", "cdta", "cdita", "cuillères à café", "cuillère à café", "c. à c.", "càc", "TL", "Teelöffel", "cucchiaini", "cucchiaino", "colheres de chá", "colher de chá", "çay kaşığı", "ملاعق صغيرة", "ملعقة صغيرة"],
    "tbsp": ["tablespoons", "tablespoon", "tbsps", "tbsp", "tbs", "tbl", "T", "قاشق غذاخوری", "قاشق غذا خوری",
             "ق‌غ", "ق غ", "قغ", "ق.غ", "cucharadas", "cucharada", "cdas", "cda", "cuillères à soupe", "cuillère à soupe", "c. à s.", "càs", "EL", "Esslöffel", "cucchiai", "cucchiaio", "colheres de sopa", "colher de sopa", "yemek kaşığı", "ملاعق كبيرة", "ملعقة كبيرة"],
    "cup": ["cups", "cup", "c", "پیمانه", "لیوان", "فنجان", "فنجون", "tazas", "taza", "tasses", "tasse", "Tassen", "tazze", "tazza", "xícaras", "xícara", "su bardağı", "bardak", "أكواب", "كوب"],
    "g": ["grams", "gram", "gr", "g", "گرم", "gramos", "gramo", "grammes", "gramme", "Gramm", "grammi", "grammo", "gramas", "grama", "غرام", "جرام", "جم", "غ"],
    "kg": ["kilograms", "kilogram", "kilos", "kilo", "kgs", "kg", "کیلوگرم", "کیلو", "kilogramos", "kilogrammes", "Kilogramm", "chilogrammi", "quilos", "quilo", "كيلوغرام", "كيلو", "كغ", "كجم"],
    "mg": ["milligrams", "milligram", "mg"],
    "ml": ["millilitres", "milliliters", "millilitre", "milliliter", "mls", "ml", "میلی‌لیتر", "میلی لیتر", "mililitros", "mililitro", "Milliliter", "millilitri", "مليلتر", "مل"],
    "l": ["litres", "liters", "litre", "liter", "l", "لیتر", "litros", "litro", "Liter", "litri", "لتر"],
    "oz": ["ounces", "ounce", "oz"],
    "fl oz": ["fluid ounces", "fluid ounce", "fl. oz", "fl oz"],
    "lb": ["pounds", "pound", "lbs", "lb"],
    "pinch": ["pinches", "pinch", "pizcas", "pizca", "pincées", "pincée", "Prisen", "Prise", "pizzichi", "pizzico", "pitadas", "pitada", "tutam", "رشة"],
    "dash": ["dashes", "dash"],
    "clove": ["cloves", "clove", "حبه", "dientes", "diente", "gousses", "gousse", "Zehen", "Zehe", "spicchi", "spicchio", "dentes", "dente", "diş", "فصوص", "فص"],
    "can": ["cans", "can", "tins", "tin", "latas", "lata", "boîtes", "boîte", "Dosen", "Dose", "lattine", "lattina", "kutu", "علبة"],
    "jar": ["jars", "jar"],
    "packet": ["packets", "packet", "packs", "pack", "pkg", "packages", "package", "بسته", "paquetes", "paquete", "sachets", "sachet", "Packungen", "Packung", "Päckchen", "bustine", "bustina", "pacotes", "pacote", "paket"],
    "slice": ["slices", "slice", "rebanadas", "rebanada", "rodajas", "rodaja", "tranches", "tranche", "Scheiben", "Scheibe", "fette", "fetta", "fatias", "fatia", "dilim", "شرائح", "شريحة"],
    "bunch": ["bunches", "bunch", "manojos", "manojo", "bottes", "botte", "Bund", "mazzi", "mazzo", "maços", "maço", "demet", "حزمة"],
    "handful": ["handfuls", "handful", "puñados", "puñado", "poignées", "poignée", "Handvoll", "manciate", "manciata", "punhados", "punhado", "avuç", "حفنة"],
    "stick": ["sticks", "stick"],
    "sprig": ["sprigs", "sprig"],
    "head": ["heads", "head"],
    "piece": ["pieces", "piece", "pcs", "pc", "عدد", "unidades", "unidad", "pièces", "pièce", "Stück", "pezzi", "pezzo", "unidade", "adet", "حبات", "حبة"],
    "drop": ["drops", "drop"],
    "sheet": ["sheets", "sheet"],
    "stalk": ["stalks", "stalk"],
    "fillet": ["fillets", "fillet"],
    "bag": ["bags", "bag"],
    "bottle": ["bottles", "bottle"],
    "block": ["blocks", "block"],
    "box": ["boxes", "box"],
    "tub": ["tubs", "tub"],
    "carton": ["cartons", "carton"],
    "pouch": ["pouches", "pouch"],
    "container": ["containers", "container"],
    "loaf": ["loaves", "loaf"],
    "ear": ["ears", "ear"],
    "splash": ["splashes", "splash"],
    "scoop": ["scoops", "scoop"],
    "knob": ["knobs", "knob"],
    "cm": ["cm"],
}

PLURAL_UNITS = {
    "cup": "cups",
    "pinch": "pinches",
    "dash": "dashes",
    "clove": "cloves",
    "can": "cans",
    "jar": "jars",
    "packet": "packets",
    "slice": "slices",
    "bunch": "bunches",
    "handful": "handfuls",
    "stick": "sticks",
    "sprig": "sprigs",
    "head": "heads",
    "piece": "pieces",
    "drop": "drops",
    "sheet": "sheets",
    "stalk": "stalks",
    "fillet": "fillets",
    "bag": "bags",
    "bottle": "bottles",
    "block": "blocks",
    "box": "boxes",
    "tub": "tubs",
    "carton": "cartons",
    "pouch": "pouches",
    "container": "containers",
    "loaf": "loaves",
    "ear": "ears",
    "splash": "splashes",
    "scoop": "scoops",
    "knob": "knobs",
}

METRIC_UNITS = {"g", "kg", "mg", "ml", "l", "cm"}

_UNIT_LOOKUP: list[tuple[str, str]] = []
for canonical, spellings in UNIT_SPELLINGS.items():
    for spelling in spellings:
        _UNIT_LOOKUP.append((spelling, canonical))
# longest spellings first so "tablespoons" wins over "t"
_UNIT_LOOKUP.sort(key=lambda pair: len(pair[0]), reverse=True)

_NUMBER = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?\s*[½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞]|\d+(?:[.,]\d+)?|[½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞])"
_QTY_RE = re.compile(
    rf"^\s*(?P<low>{_NUMBER})(?:\s*(?:-|–|—|to|or)\s*(?P<high>{_NUMBER}))?",
    re.IGNORECASE,
)


def parse_number(raw: str) -> Fraction | None:
    """Turn '1 1/2', '1½', '0.5', '½' or '2,5' into a Fraction."""
    raw = raw.strip()
    if not raw:
        return None
    total = Fraction(0)
    found = False
    for ch, value in UNICODE_FRACTIONS.items():
        if ch in raw:
            total += value
            raw = raw.replace(ch, " ")
            found = True
    for part in raw.split():
        part = part.replace(",", ".")
        try:
            if "/" in part:
                num, den = part.split("/", 1)
                if int(den) == 0:
                    return None
                total += Fraction(int(num), int(den))
            else:
                total += Fraction(part)
            found = True
        except (ValueError, ZeroDivisionError):
            return None
    return total if found else None


@dataclass
class ParsedIngredient:
    low: Fraction | None
    high: Fraction | None
    unit: str | None
    unit_text: str
    name: str
    original: str


def _unit_pattern(spelling: str, canonical: str) -> re.Pattern:
    if len(spelling) <= 1 and canonical in ("tsp", "tbsp", "cup", "l"):
        # single-letter units only count when followed by a space or dot
        return re.compile(rf"^{re.escape(spelling)}(?:\.|\s)", 0 if spelling in ("T", "t") else re.IGNORECASE)
    # German EL and TL are capitals; "el" is also Spanish for "the"
    return re.compile(rf"^{re.escape(spelling)}\.?(?=\s|$|\)|,)", 0 if spelling in ("EL", "TL") else re.IGNORECASE)


# Made once: there are more of them than Python remembers by itself, and every line of every recipe is held against them.
_UNIT_PATTERNS = [(_unit_pattern(spelling, canonical), canonical) for spelling, canonical in _UNIT_LOOKUP]


def _match_unit(rest: str) -> tuple[str | None, str, str]:
    """Return (canonical unit, unit text as written, remaining text)."""
    stripped = rest.lstrip()
    for pattern, canonical in _UNIT_PATTERNS:
        m = pattern.match(stripped)
        if m:
            unit_text = m.group(0).strip()
            return canonical, unit_text, stripped[m.end():].strip()
    return None, "", stripped


# Persian lines put the amount last: "کره ۲۰ گرم", "پیاز نگینی ۲.۵ پیمانه", "شیر حدودا ۳ لیوان".
_PERSIAN_LETTERS = re.compile(r"[\u0600-\u06FF]")
_TRAILING_QTY_RE = re.compile(
    rf"^(?P<name>.*?[^\d\s.,/])\s*(?P<low>{_NUMBER})(?:\s*(?:-|–|—|تا|الی)\s*(?P<high>{_NUMBER}))?(?P<rest>\D*)$"
)
_ABOUT = re.compile(r"\s+(?:حدودا|حدوداً|حدود|تقریبا|تقریباً)$")


def _trailing_amount(original: str) -> ParsedIngredient | None:
    """A Persian line whose amount comes after the name, read as if the amount came first."""
    if not _PERSIAN_LETTERS.search(original):
        return None
    m = _TRAILING_QTY_RE.match(original.replace("٫", "."))
    if not m:
        return None
    low = parse_number(m.group("low"))
    if low is None:
        return None
    high = parse_number(m.group("high")) if m.group("high") else None
    rest = m.group("rest").strip()
    unit, unit_text, remaining = _match_unit(rest) if rest else (None, "", "")
    if remaining:
        return None  # more words after the amount: not an amount at the end
    name = _ABOUT.sub("", m.group("name").strip(" -–:،"))
    return ParsedIngredient(low, high, unit, unit_text, name, original)


def parse_ingredient(text: str) -> ParsedIngredient:
    original = text.strip()
    m = _QTY_RE.match(original)
    if not m:
        return _trailing_amount(original) or ParsedIngredient(None, None, None, "", original, original)
    low = parse_number(m.group("low"))
    high = parse_number(m.group("high")) if m.group("high") else None
    rest = original[m.end():]
    # quantities glued to units like "200g" or "2tbsp"
    unit, unit_text, remaining = _match_unit(rest)
    if unit is None:
        remaining = rest.strip()
    # "2 cups of flour", "2 tazas de harina", "250 g de farine", "3 spicchi d'aglio", "200 g di spaghetti"
    remaining = re.sub(r"^(?:of|de\s+la|de\s+los|de\s+las|del|de|du|des|di|da|do)\s+|^d['’]", "", remaining, flags=re.IGNORECASE)
    return ParsedIngredient(low, high, unit, unit_text, remaining, original)


def format_number(value: Fraction, unit: str | None) -> str:
    if value <= 0:
        return "0"
    if unit in METRIC_UNITS:
        if unit in ("g", "ml", "mg"):
            if value >= 10:
                return str(int(round(float(value))))
            return _trim(float(value), 1)
        return _trim(float(value), 2)
    whole = int(value)
    remainder = value - whole
    nice = [Fraction(0), Fraction(1, 8), Fraction(1, 4), Fraction(1, 3), Fraction(3, 8),
            Fraction(1, 2), Fraction(5, 8), Fraction(2, 3), Fraction(3, 4), Fraction(7, 8), Fraction(1)]
    closest = min(nice, key=lambda f: abs(f - remainder))
    if abs(closest - remainder) > Fraction(1, 16) and whole < 10:
        return _trim(float(value), 2)
    if closest == 1:
        whole += 1
        closest = Fraction(0)
    if whole >= 10 and closest not in (Fraction(0), Fraction(1, 2)):
        return str(int(round(float(value))))
    glyphs = {
        Fraction(1, 8): "⅛", Fraction(1, 4): "¼", Fraction(1, 3): "⅓", Fraction(3, 8): "⅜",
        Fraction(1, 2): "½", Fraction(5, 8): "⅝", Fraction(2, 3): "⅔", Fraction(3, 4): "¾",
        Fraction(7, 8): "⅞",
    }
    if closest == 0:
        return str(whole)
    if whole == 0:
        return glyphs[closest]
    return f"{whole}{glyphs[closest]}"


def _trim(value: float, places: int) -> str:
    text = f"{value:.{places}f}".rstrip("0").rstrip(".")
    return text or "0"


_PREP_WORDS = re.compile(
    r"\b(finely|roughly|thinly|freshly|coarsely|chopped|diced|minced|sliced|grated|crushed|"
    r"peeled|softened|melted|beaten|divided|optional|to taste|at room temperature|room temperature|"
    r"cut into[^,]*|plus more[^,]*|or more[^,]*|for serving|for garnish|to serve|packed|sifted|"
    r"drained|rinsed|halved|quartered|trimmed|deseeded|seeded|cubed|shredded|julienned|large|small|medium)\b",
    re.IGNORECASE,
)


def grocery_name(name: str) -> str:
    """Shorten an ingredient description to what you would look for in a shop."""
    cleaned = re.sub(r"\([^)]*\)", " ", name)
    cleaned = cleaned.split(",")[0]
    cleaned = re.split(r"\s+(?:for|to)\s+(?:the|serve|serving|garnish|taste)\b", cleaned, flags=re.IGNORECASE)[0]
    cleaned = _PREP_WORDS.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–•*,.;:")
    return cleaned or name.strip()


@dataclass
class GroceryLine:
    name: str
    amount: str
    unit: str | None
    quantity: Fraction | None


# "340 g bag frozen spinach" is 340 g of frozen spinach, "2 (400 g) cans tomatoes" two cans, "a dash of hot sauce" hot sauce.
_PACKS = r"bags?|blocks?|bottles?|boxes|box|cans?|cartons?|containers?|jars?|packages?|packets?|packs?|pouches|pouch|tins?|tubs?"
_PACK = re.compile(rf"^(?:{_PACKS})\s+(?:of\s+)?(?=[^\s,(])", re.IGNORECASE)
_SIZE = re.compile(rf"^(\s*{_NUMBER}\s+)\(?\s*\d+(?:[.,]\d+)?\s*-?\s*(?:g|kg|ml|l|oz|ounces?|lb|pounds?)\.?\s*\)?\s+(?=(?:{_PACKS})\s)", re.IGNORECASE)
_A_BIT = re.compile(r"^(?:an?|some|(?:a )?few|a couple of)\s+(?:(?:good|big|generous|little|small|large)\s+)?"
                    r"(?:pinch|dash|splash|handful|knob|drizzle|sprinkle|sprinkling|bunch|bit|touch|glug|drop|squeeze|sprig|leaf|leave|slice|clove)(?:e?s)?\s+of\s+", re.IGNORECASE)


def to_grocery(text: str, factor: float | Fraction = 1) -> GroceryLine:
    parsed = parse_ingredient(_SIZE.sub(r"\1", _A_BIT.sub("", text.strip())))
    factor = Fraction(factor).limit_denominator(100)
    what = parsed.name
    pack = _PACK.match(what) if parsed.unit in ("g", "kg", "ml", "l", "oz", "fl oz", "lb") else None
    if pack:  # 400 g of tomatoes from a can aren't 400 g of tomatoes
        what = ("canned " if re.match(r"(?:can|tin)s?\s", what, re.IGNORECASE) else "") + what[pack.end():]
    name = grocery_name(what) if what else grocery_name(text)
    if parsed.low is None:
        return GroceryLine(name=name, amount="", unit=None, quantity=None)
    qty = (parsed.high or parsed.low) * factor
    amount = format_number(qty, parsed.unit)
    if parsed.unit:
        unit_label = parsed.unit
        if qty > 1 and parsed.unit in PLURAL_UNITS:
            unit_label = PLURAL_UNITS[parsed.unit]
        amount = f"{amount} {unit_label}"
    return GroceryLine(name=name, amount=amount, unit=parsed.unit, quantity=qty)


def merge_amounts(existing_amount: str, new: GroceryLine) -> str | None:
    """Add a new amount onto an existing grocery amount when the units match. "" when neither says how much. None when they
    can't be one: another unit, or only one of them says how much. Then "1 cup" would look like enough for both."""
    if not existing_amount and not new.amount:
        return ""
    if not existing_amount or new.quantity is None:
        return None
    current = parse_ingredient(existing_amount + " x")
    if current.low is None or current.unit != new.unit:
        return None
    total = current.low + new.quantity
    amount = format_number(total, new.unit)
    if new.unit:
        label = PLURAL_UNITS.get(new.unit, new.unit) if total > 1 else new.unit
        amount = f"{amount} {label}"
    return amount


CATEGORIES = [
    "Fruit & veg",
    "Meat & seafood",
    "Dairy & eggs",
    "Bakery",
    "Pantry",
    "Herbs & spices",
    "Frozen",
    "Drinks",
    "Household",
    "Other",
]

_CATEGORY_WORDS: list[tuple[str, list[str]]] = [
    ("Frozen", ["frozen", "ice cream", "ice"]),
    ("Herbs & spices", [
        "salt", "pepper", "peppercorn", "cumin", "paprika", "turmeric", "cinnamon", "nutmeg", "clove",
        "cardamom", "saffron", "oregano", "thyme", "rosemary", "basil", "parsley", "coriander", "cilantro",
        "dill", "mint", "sage", "bay leaf", "bay leaves", "chilli flakes", "chili flakes", "chili powder",
        "chilli powder", "cayenne", "curry powder", "garam masala", "sumac", "za'atar", "zaatar", "allspice",
        "fennel seed", "mustard seed", "star anise", "vanilla", "seasoning", "spice", "chives", "tarragon",
        "fenugreek", "baharat", "advieh", "dried lime", "five spice",
    ]),
    ("Meat & seafood", [
        "chicken", "beef", "lamb", "pork", "mince", "steak", "bacon", "ham", "sausage", "turkey", "duck",
        "veal", "salmon", "tuna", "prawn", "shrimp", "fish", "cod", "barramundi", "snapper", "squid",
        "calamari", "mussel", "scallop", "crab", "lobster", "anchov", "chorizo", "prosciutto", "salami",
        "pancetta", "brisket", "rib", "thigh", "breast", "drumstick", "fillet", "goat", "kebab",
    ]),
    ("Dairy & eggs", [
        "milk", "cream", "butter", "cheese", "yoghurt", "yogurt", "egg", "parmesan", "mozzarella",
        "cheddar", "feta", "ricotta", "mascarpone", "halloumi", "ghee", "sour cream", "creme fraiche",
        "crème fraîche", "buttermilk", "labneh", "kashk", "custard",
    ]),
    ("Bakery", [
        "bread", "baguette", "bun", "roll", "tortilla", "wrap", "pita", "pitta", "naan", "lavash",
        "brioche", "croissant", "bagel", "sourdough", "flatbread", "muffin",
    ]),
    ("Drinks", ["wine", "beer", "juice", "soda", "coffee", "tea", "sparkling water", "tonic", "rum", "vodka", "whisky", "gin"]),
    ("Household", ["foil", "baking paper", "parchment", "paper towel", "cling wrap", "zip bag", "skewer"]),
    ("Fruit & veg", [
        "onion", "garlic", "tomato", "potato", "carrot", "celery", "capsicum", "bell pepper", "chilli",
        "chili", "jalapeño", "jalapeno", "lettuce", "spinach", "kale", "cabbage", "broccoli", "cauliflower",
        "zucchini", "courgette", "eggplant", "aubergine", "cucumber", "mushroom", "pumpkin", "squash",
        "sweet potato", "corn", "pea", "bean sprout", "green bean", "asparagus", "leek", "shallot",
        "spring onion", "scallion", "ginger", "lemon", "lime", "orange", "apple", "banana", "berry",
        "berries", "strawberr", "blueberr", "raspberr", "grape", "mango", "pineapple", "avocado", "peach",
        "pear", "plum", "cherry", "cherries", "pomegranate", "watermelon", "melon", "kiwi", "date",
        "fig", "rocket", "arugula", "beetroot", "radish", "turnip", "fennel", "herbs", "salad", "lemongrass",
        "bok choy", "pak choy", "okra", "artichoke", "sprout", "quince",
    ]),
    ("Pantry", [
        "flour", "sugar", "rice", "pasta", "spaghetti", "noodle", "oil", "vinegar", "sauce", "stock",
        "broth", "honey", "syrup", "oat", "cereal", "baking powder", "baking soda", "bicarb", "yeast",
        "cocoa", "chocolate", "nut", "almond", "walnut", "pistachio", "cashew", "peanut", "seed", "lentil",
        "chickpea", "bean", "quinoa", "couscous", "bulgur", "barley", "breadcrumb", "panko", "cornflour",
        "cornstarch", "tomato paste", "passata", "coconut", "jam", "mustard", "mayo", "mayonnaise", "ketchup",
        "tahini", "paste", "can", "tin", "raisin", "sultana", "cranberr", "gelatin", "cracker", "chip",
        "tortilla chip", "water", "molasses", "pomegranate molasses", "rose water", "soy",
    ]),
]


# words that other words begin with: iceberg, ginger, rump, teaspoon, hamburger
_WHOLE = {"ice", "gin", "rum", "tea", "ham", "rib", "cod"}
_CATEGORY_PATTERNS = [
    (category, re.compile(r"\b(?:" + "|".join(re.escape(word) + (r"(?:e?s)?\b" if word in _WHOLE else "") for word in words) + ")"))
    for category, words in _CATEGORY_WORDS
]


def categorize(name: str) -> str:
    lowered = name.lower()
    # specific items first, in order, so "garlic powder" wins over "garlic"
    specific = [
        ("canned", "Pantry"),
        ("tomato paste", "Pantry"),
        ("tomato sauce", "Pantry"),
        ("baking soda", "Pantry"),
        ("bicarb", "Pantry"),
        ("coconut milk", "Pantry"),
        ("coconut cream", "Pantry"),
        ("soy sauce", "Pantry"),
        ("fish sauce", "Pantry"),
        ("peanut", "Pantry"),
        ("almond milk", "Dairy & eggs"),
        ("oat milk", "Dairy & eggs"),
        ("sweet potato", "Fruit & veg"),
        ("green beans", "Fruit & veg"),
        ("black pepper", "Herbs & spices"),
        ("white pepper", "Herbs & spices"),
        ("bell pepper", "Fruit & veg"),
        ("red pepper", "Fruit & veg"),
        ("green pepper", "Fruit & veg"),
        ("yellow pepper", "Fruit & veg"),
        ("chicken stock", "Pantry"),
        ("beef stock", "Pantry"),
        ("vegetable stock", "Pantry"),
        ("chicken broth", "Pantry"),
        ("beef broth", "Pantry"),
        ("garlic powder", "Herbs & spices"),
        ("garlic", "Fruit & veg"),
        ("onion powder", "Herbs & spices"),
        ("ginger powder", "Herbs & spices"),
        ("ground ginger", "Herbs & spices"),
        ("lemon juice", "Fruit & veg"),
        ("lime juice", "Fruit & veg"),
        ("frozen", "Frozen"),
        ("puff pastry", "Frozen"),
        ("ice cream", "Frozen"),
        ("cream cheese", "Dairy & eggs"),
        ("pomegranate molasses", "Pantry"),
        ("rose water", "Pantry"),
        ("olive oil", "Pantry"),
        ("vinegar", "Pantry"),
        ("bay leaves", "Herbs & spices"),
        ("bay leaf", "Herbs & spices"),
        ("chilli flakes", "Herbs & spices"),
        ("chili flakes", "Herbs & spices"),
        ("kidney beans", "Pantry"),
        ("black beans", "Pantry"),
        ("baked beans", "Pantry"),
        ("cannellini", "Pantry"),
        ("eggplant", "Fruit & veg"),
        ("butternut", "Fruit & veg"),
        ("cornflour", "Pantry"),
        ("cornstarch", "Pantry"),
        ("corn flour", "Pantry"),
        ("rolled oats", "Pantry"),
        ("breadcrumbs", "Pantry"),
        ("bread crumbs", "Pantry"),
    ]
    for phrase, category in specific:
        if phrase in lowered:
            return category
    for category, pattern in _CATEGORY_PATTERNS:
        if pattern.search(lowered):
            return category
    return "Other"
