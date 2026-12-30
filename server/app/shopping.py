"""What a recipe's line is called in a shop: "برنج آبکش شده" is rice, "1 cup cooked, shredded chicken" is chicken.

The grocery list is in English like the rest of the app, whatever language the recipe is in, so the same food from two
recipes is one row and lands in its aisle. Persian goes by the table below; a food it doesn't know keeps its own words.
Only for the list: "What can I cook?", the evening before and the pantry read the recipe's own words (ingredients.py).
"""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache

from . import db, fridge
from .ingredients import GroceryLine, categorize, merge_amounts, parse_ingredient

log = logging.getLogger("dishstash.shopping")

# name in the shop: what Persian recipes call it
_FOODS = {
    # meat and fish
    "chicken": "مرغ,گوشت مرغ,مرغ کامل", "chicken breast": "سینه مرغ,فیله سینه مرغ,سینه", "chicken thighs": "ران مرغ,ران و سینه مرغ,ساق مرغ,ران",
    "chicken tenders": "فیله مرغ", "chicken wings": "بال مرغ,بال و بازو,بازوی مرغ,بال و کتف مرغ,بال", "minced chicken": "مرغ چرخ کرده,سینه مرغ چرخ کرده",
    "chicken stock": "آب مرغ,عصاره مرغ,قلم مرغ", "beef stock": "عصاره گوشت,آب گوشت,آب قلم", "meat": "گوشت,گوشت خورشتی,گوشت خورشی,گوشت آبگوشتی",
    "mince": "گوشت چرخ کرده,گوشت چرخکرده,گوشت چرخ شده,چرخ کرده,چرخکرده", "lamb": "گوشت گوسفندی,گوشت گوسفند,گوسفندی,گوسفند,گوشت بره,بره",
    "beef": "گوشت گوساله,گوساله,گوشت گاو,راسته گوساله,راسته,مغز ران", "lamb mince": "گوشت چرخ کرده گوسفندی,گوشت چرخ کرده گوسفند", "beef mince": "گوشت چرخ کرده گوساله",
    "steak": "استیک", "fillet steak": "فیله گوساله,فیله گوسفندی,فیله", "lamb shanks": "ماهیچه,ماهیچه گوسفندی", "lamb neck": "گردن,گردن گوسفندی", "lamb shoulder": "سردست,کتف",
    "tongue": "زبان,زبان گوساله,زبان گوسفندی", "liver": "جگر,دل و جگر", "chicken liver": "جگر مرغ", "lamb tail fat": "دنبه", "bones": "استخوان,قلم,قلم گوساله", "sheep's head and feet": "کله پاچه",
    "turkey": "بوقلمون", "duck": "اردک", "quail": "بلدرچین", "sausages": "سوسیس", "cold cuts (kalbas)": "کالباس", "ham": "ژامبون", "chicken nuggets": "ناگت,ناگت مرغ", "burger patties": "همبرگر",
    "gelatine": "ژلاتین,پودر ژلاتین", "fish": "ماهی,ماهی سفید,فیله ماهی", "salmon": "سالمون,ماهی سالمون,فیله سالمون", "trout": "قزل آلا,ماهی قزل آلا", "canned tuna": "تن ماهی,تن,کنسرو ماهی,کنسرو تن ماهی",
    "kingfish": "شیر ماهی,ماهی شیر", "prawns": "میگو", "crab": "خرچنگ", "caviar": "خاویار", "smoked fish": "ماهی دودی",
    # dairy and eggs
    "eggs": "تخم مرغ,زرده,سفیده,زرده تخم مرغ,سفیده تخم مرغ", "milk": "شیر,شیر پرچرب,شیر کم چرب", "butter": "کره", "cheese": "پنیر", "feta cheese": "پنیر فتا,پنیر سفید,پنیر تبریز,پنیر لیقوان",
    "mozzarella": "پنیر پیتزا,پنیر موزارلا,موزارلا", "parmesan": "پنیر پارمزان,پارمزان", "cheddar cheese": "پنیر چدار,چدار", "gouda cheese": "پنیر گودا,گودا", "cream cheese": "پنیر خامه ای",
    "haloumi": "پنیر حلومی,حلومی", "cream": "خامه,خامه صبحانه,خامه قنادی,سرشیر", "yoghurt": "ماست", "Greek yoghurt": "ماست یونانی,ماست چکیده,ماست چکیده پرچرب,ماست غلیظ", "kashk (whey sauce)": "کشک",
    "doogh (yoghurt drink)": "دوغ", "ghee": "روغن حیوانی,روغن کرمانشاهی,روغن زرد", "milk powder": "شیر خشک", "condensed milk": "شیر عسلی", "ice cream": "بستنی", "dried whey (ghara ghoroot)": "قره قروت",
    # bread
    "bread": "نان,نون,نان تست,نون تست", "baguette": "باگت,نان باگت,نون باگت", "bread rolls": "نان ساندویچی,نون ساندویچی,ساندویچی", "burger buns": "نان همبرگر,نون همبرگر", "pita bread": "نان پیتا,پیتا",
    "flatbread": "تافتون,بربری,سنگک,نان بربری,نان سنگک,نان تافتون,نون سنگک,نون بربری", "lavash bread": "لواش,نان لواش,نون لواش", "tortilla wraps": "تورتیلا,نان تورتیلا",
    # pantry
    "rice": "برنج,برنج ایرانی,برنج دودی,برنج پخته,برنج آبکش", "brown rice": "برنج قهوه ای", "rice flour": "آرد برنج", "flour": "آرد,ارد,آرد گندم,آرد سفید,آرد نان,آرد قنادی", "cornflour": "آرد ذرت,نشاسته,نشاسته ذرت", "wheat starch": "نشاسته گندم,نشاسته گل",
    "chickpea flour": "آرد نخودچی,آرد نخود", "roasted chickpeas": "نخودچی", "breadcrumbs": "پودر سوخاری,آرد سوخاری,پودر نان", "semolina": "سمولینا,آرد سمولینا", "noodles": "رشته,نودل,رشته فرنگی",
    "aash noodles (reshteh)": "رشته آشی,رشته آش", "toasted noodles (reshteh polo)": "رشته پلویی,رشته پلو", "pasta": "ماکارونی,پاستا", "spaghetti": "اسپاگتی", "lasagne sheets": "ورق لازانیا,لازانیا,ورقه لازانیا", "penne": "پنه,پاستا پنه",
    "bulgur": "بلغور,بلغور گندم", "barley": "جو,جو پوست کنده,جو پرک", "rolled oats": "جو دوسر,جو دو سر,پرک جو دوسر", "wheat": "گندم,گندم پوست کنده", "quinoa": "کینوا",
    "chickpeas": "نخود", "lentils": "عدس", "red lentils": "دال عدس,عدس قرمز", "split peas": "لپه", "mung beans": "ماش", "kidney beans": "لوبیا قرمز", "pinto beans": "لوبیا چیتی", "white beans": "لوبیا سفید", "black-eyed peas": "لوبیا چشم بلبلی",
    "beans": "لوبیا", "broad beans": "باقالی,باقلا,باقالی سبز", "sugar": "شکر,قند", "brown sugar": "شکر قهوه ای", "icing sugar": "پودر قند,پودر شکر,خاکه قند", "rock candy": "نبات", "honey": "عسل", "grape syrup": "شیره,شیره انگور", "date syrup": "شیره خرما",
    "syrup": "شربت", "jam": "مربا", "tomato paste": "رب,رب گوجه,رب گوجه فرنگی", "pomegranate molasses": "رب انار", "tomato sauce": "سس گوجه,سس گوجه فرنگی,کچاپ,سس کچاپ,سس قرمز", "mayonnaise": "سس مایونز,مایونز", "mustard": "خردل,سس خردل",
    "soy sauce": "سس سویا,سویا سس", "hot sauce": "سس تند,سس فلفل", "white sauce": "سس بشامل", "oil": "روغن,روغن مایع,روغن سرخ کردنی,روغن نباتی,روغن جامد", "olive oil": "روغن زیتون", "sesame oil": "روغن کنجد", "coconut oil": "روغن نارگیل",
    "vinegar": "سرکه,سرکه سفید", "apple cider vinegar": "سرکه سیب", "balsamic vinegar": "سرکه بالزامیک,بالزامیک", "rose water": "گلاب", "orange blossom water": "بهارنارنج,عرق بهارنارنج", "verjuice": "آبغوره,آب غوره", "sour grapes": "غوره",
    "tamarind paste": "تمبر هندی,تمر هندی", "baking powder": "بیکینگ پودر,بکینگ پودر", "baking soda": "جوش شیرین", "yeast": "مایه خمیر,خمیر مایه,خمیرمایه,مخمر", "cocoa powder": "پودر کاکائو,کاکائو", "chocolate": "شکلات,شکلات تخته ای", "dark chocolate": "شکلات تلخ",
    "cake": "کیک", "biscuits": "بیسکویت,بیسکوئیت", "chips": "چیپس", "barberries (zereshk)": "زرشک", "walnuts": "گردو,مغز گردو,پودر گردو", "almonds": "بادام,مغز بادام,بادام درختی", "slivered almonds": "خلال بادام", "almond meal": "پودر بادام,آرد بادام", "pistachios": "پسته,مغز پسته,پودر پسته",
    "slivered pistachios": "خلال پسته", "hazelnuts": "فندق", "cashews": "بادام هندی", "peanuts": "بادام زمینی", "peanut butter": "کره بادام زمینی", "sesame seeds": "کنجد", "tahini": "ارده", "nigella seeds": "سیاه دانه", "basil seeds": "تخم شربتی",
    "raisins": "کشمش", "black raisins": "مویز", "dried plums": "آلو خشک,آلو بخارا,آلو,آلوی خورشتی", "dried apricots": "برگه زردآلو,قیسی", "desiccated coconut": "پودر نارگیل", "coconut milk": "شیر نارگیل", "almond milk": "شیر بادام",
    "vegetable stock": "عصاره سبزیجات,آب سبزیجات", "vine leaves": "برگ مو", "pickled cucumbers": "خیارشور,خیار شور", "pickles": "ترشی", "olives": "زیتون", "dried limes": "لیمو عمانی,لیمو امانی,پودر لیمو عمانی", "canned corn": "کنسرو ذرت",
    "filo pastry": "خمیر یوفکا,یوفکا", "puff pastry": "خمیر هزارلا,هزارلا", "pizza dough": "خمیر پیتزا,نان پیتزا", "dough": "خمیر", "soy protein": "سویا,پروتئین سویا", "coffee": "قهوه", "tea": "چای",
    # fruit and vegetables
    "onions": "پیاز", "red onions": "پیاز قرمز", "crispy fried onions": "پیاز داغ,پیازداغ", "spring onions": "پیازچه", "garlic": "سیر", "tomatoes": "گوجه,گوجه فرنگی", "cherry tomatoes": "گوجه گیلاسی", "potatoes": "سیب زمینی", "sweet potatoes": "سیب زمینی شیرین",
    "carrots": "هویج", "capsicums": "فلفل دلمه,فلفل دلمه ای", "green chillies": "فلفل سبز,فلفل سبز تند", "chillies": "فلفل تند,فلفل قرمز تازه", "cucumbers": "خیار", "lettuce": "کاهو", "spinach": "اسفناج", "cabbage": "کلم,کلم سفید,برگ کلم", "red cabbage": "کلم قرمز",
    "cauliflower": "گل کلم", "broccoli": "بروکلی,کلم بروکلی", "kohlrabi": "کلم قمری", "celery": "کرفس", "garlic chives": "تره", "leeks": "تره فرنگی", "mushrooms": "قارچ", "eggplants": "بادمجان", "zucchini": "کدو,کدو سبز,کدو خورشتی", "pumpkin": "کدو حلوایی,کدو تنبل",
    "peas": "نخود فرنگی", "green beans": "لوبیا سبز", "corn": "ذرت,بلال", "radishes": "تربچه,ترب", "beetroot": "چغندر,لبو", "turnips": "شلغم", "okra": "بامیه", "avocados": "آووکادو", "rhubarb": "ریواس", "cardoon": "کنگر", "quinces": "به,میوه به",
    "lemons": "لیمو,لیموترش,لیمو ترش,لیمو شیرین", "lemon juice": "آبلیمو,آب لیمو,آب لیمو ترش,آبلیموی تازه", "oranges": "پرتقال,پوست پرتقال,خلال پرتقال,خلال پوست پرتقال", "sour oranges": "نارنج", "sour orange juice": "آب نارنج", "apples": "سیب,سیب درختی", "bananas": "موز",
    "strawberries": "توت فرنگی", "sour cherries": "آلبالو", "cherries": "گیلاس", "pomegranates": "انار,دانه انار", "grapes": "انگور", "dates": "خرما", "figs": "انجیر", "peaches": "هلو", "apricots": "زردآلو", "pears": "گلابی", "mangoes": "انبه",
    "pineapple": "آناناس", "watermelon": "هندوانه", "kiwifruit": "کیوی", "coconut": "نارگیل", "fresh ginger": "زنجبیل تازه", "shallots": "موسیر", "parsley": "جعفری", "coriander": "گشنیز", "mint": "نعنا,نعناع", "dill": "شوید,شبت", "basil": "ریحان", "tarragon": "ترخون",
    "fresh herbs": "سبزی,سبزی خوردن,سبزیجات معطر,سبزی تازه", "herbs for ghormeh sabzi": "سبزی قورمه,سبزی قورمه سبزی", "herbs for aash": "سبزی آش", "herbs for rice": "سبزی پلو,سبزی پلویی", "herbs for kuku": "سبزی کوکو", "vegetables": "سبزیجات", "savory (marzeh)": "مرزه", "fenugreek": "شنبلیله",
    # spices
    "salt": "نمک", "salt and pepper": "نمک و فلفل,نمک و فلفل سیاه,نمک فلفل", "pepper": "فلفل", "black pepper": "فلفل سیاه,پودر فلفل سیاه", "chilli powder": "فلفل قرمز,پودر فلفل قرمز,پودر فلفل,پودر چیلی", "chilli flakes": "پول بیبر,پرک فلفل,فلفل پرک",
    "turmeric": "زردچوبه", "cinnamon": "دارچین,پودر دارچین", "cinnamon sticks": "چوب دارچین", "cardamom": "هل,پودر هل", "saffron": "زعفران", "paprika": "پاپریکا,پودر پاپریکا", "cumin": "زیره,زیره سبز,پودر زیره", "caraway seeds": "زیره سیاه", "sumac": "سماق",
    "mixed spice (advieh)": "ادویه,ادویه پلویی,ادویه پلو,ادویه خورشتی", "curry powder": "پودر کاری,ادویه کاری,کاری", "garlic powder": "پودر سیر", "onion powder": "پودر پیاز", "oregano or thyme": "آویشن", "bay leaves": "برگ بو", "nutmeg": "جوز هندی,جوز", "cloves": "میخک",
    "vanilla": "وانیل", "ground ginger": "زنجبیل,پودر زنجبیل", "dried mint": "نعنا خشک,نعناع خشک,نعنا داغ,نعناداغ", "dried rose petals": "گل محمدی,پودر گل سرخ,گل سرخ", "coriander seeds": "تخم گشنیز,پودر گشنیز", "dried dill": "شوید خشک", "rosemary": "رزماری", "angelica powder (golpar)": "گلپر",
    # the rest
    "water": "آب,آب جوش,آب سرد,آب گرم,آب ولرم", "ice": "یخ", "skewers": "سیخ,سیخ چوبی", "foil": "فویل", "baking paper": "کاغذ روغنی",
}
_AISLES = {
    "barberries (zereshk)": "Pantry", "dried plums": "Pantry", "dried apricots": "Pantry", "aash noodles (reshteh)": "Pantry", "kashk (whey sauce)": "Dairy & eggs", "dried whey (ghara ghoroot)": "Dairy & eggs", "milk powder": "Pantry", "condensed milk": "Pantry",
    "doogh (yoghurt drink)": "Dairy & eggs", "chicken stock": "Pantry", "beef stock": "Pantry", "canned tuna": "Pantry", "canned corn": "Pantry", "chickpea flour": "Pantry", "roasted chickpeas": "Pantry", "chicken nuggets": "Frozen", "quinces": "Fruit & veg",
    "meat": "Meat & seafood", "tongue": "Meat & seafood", "liver": "Meat & seafood", "lamb tail fat": "Meat & seafood", "bones": "Meat & seafood", "quail": "Meat & seafood", "trout": "Meat & seafood", "caviar": "Meat & seafood", "burger patties": "Meat & seafood",
    "sheep's head and feet": "Meat & seafood", "cold cuts (kalbas)": "Meat & seafood", "gouda cheese": "Dairy & eggs", "haloumi": "Dairy & eggs", "semolina": "Pantry", "toasted noodles (reshteh polo)": "Pantry", "lasagne sheets": "Pantry", "penne": "Pantry", "wheat": "Pantry", "wheat starch": "Pantry",
    "split peas": "Pantry", "mung beans": "Pantry", "black-eyed peas": "Pantry", "pinto beans": "Pantry", "white beans": "Pantry", "broad beans": "Fruit & veg", "beans": "Pantry", "rock candy": "Pantry", "verjuice": "Pantry", "tamarind paste": "Pantry", "biscuits": "Pantry", "sour grapes": "Fruit & veg",
    "peanut butter": "Pantry", "almond milk": "Dairy & eggs", "orange blossom water": "Pantry", "vine leaves": "Pantry", "pickled cucumbers": "Pantry", "pickles": "Pantry", "olives": "Pantry", "dried limes": "Herbs & spices", "filo pastry": "Frozen", "puff pastry": "Frozen", "pizza dough": "Bakery", "dough": "Bakery", "date syrup": "Pantry",
    "grape syrup": "Pantry", "white sauce": "Pantry", "hot sauce": "Pantry", "crispy fried onions": "Pantry", "garlic chives": "Fruit & veg", "green chillies": "Fruit & veg", "chillies": "Fruit & veg", "kohlrabi": "Fruit & veg", "rhubarb": "Fruit & veg", "cardoon": "Fruit & veg", "sour orange juice": "Fruit & veg",
    "apricots": "Fruit & veg", "kiwifruit": "Fruit & veg", "coconut": "Fruit & veg", "beetroot": "Fruit & veg", "parsley": "Fruit & veg", "coriander": "Fruit & veg", "mint": "Fruit & veg", "dill": "Fruit & veg", "basil": "Fruit & veg", "tarragon": "Fruit & veg", "vegetables": "Fruit & veg", "savory (marzeh)": "Fruit & veg",
    "fenugreek": "Fruit & veg", "herbs for ghormeh sabzi": "Fruit & veg", "herbs for aash": "Fruit & veg", "herbs for rice": "Fruit & veg", "herbs for kuku": "Fruit & veg", "fresh herbs": "Fruit & veg", "caraway seeds": "Herbs & spices", "dried rose petals": "Herbs & spices", "coriander seeds": "Herbs & spices",
    "nigella seeds": "Herbs & spices", "basil seeds": "Pantry", "angelica powder (golpar)": "Herbs & spices", "rose water": "Pantry", "soy protein": "Pantry", "dates": "Fruit & veg", "water": "Drinks", "cake": "Bakery", "kingfish": "Meat & seafood", "hazelnuts": "Pantry", "dried herbs": "Herbs & spices",
}

_MARKS = re.compile(r"[\u064b-\u0652\u0670]")
_ENGLISH = {fridge.plain(word): shop for shop, words in _FOODS.items() for word in words.split(",")}
# "به" is also "to", so it is only the fruit when it stands alone
_FOOD = re.compile(r"(?<!\w)(" + "|".join(sorted((re.escape(word) for word in _ENGLISH if word != "به"), key=len, reverse=True)) + r")(?: ?(?:های|ها|ی))?(?!\w)")
# In front of a food it makes another thing of it: "پودر X" is X powder.
_MADE = {"پودر": "{} powder", "روغن": "{} oil", "سس": "{} sauce", "آرد": "{} flour", "عصاره": "{} extract", "شربت": "{} syrup", "مربا": "{} jam", "مربای": "{} jam", "سرکه": "{} vinegar", "شیر": "{} milk",
         "کنسرو": "canned {}", "سوپ": "{} soup", "ترشی": "pickled {}", "چیپس": "{} chips"}
_JUICE = {"oranges": "orange juice", "pomegranates": "pomegranate juice", "apples": "apple juice", "sour cherries": "sour cherry juice", "pineapple": "pineapple juice", "carrots": "carrot juice", "tomatoes": "tomato juice"}
_FROZEN = re.compile(r"(?<!\w)(?:منجمد|یخ زده|فریزری)(?!\w)")
_DRIED = re.compile(r"(?<!\w)خشک(?: شده)?(?!\w)")
_DRY = {"parsley", "coriander", "dill", "basil", "tarragon", "fenugreek", "fresh herbs", "savory (marzeh)", "garlic chives", "figs", "sour cherries", "apples", "mushrooms", "garlic", "shallots"}
_WHY = re.compile(r"\s(?:برای|جهت|در صورت)\s.*$|(?<!\w)به (?:دلخواه|(?:مقدار|میزان|اندازه|قدر)(?: (?:لازم|کافی|دلخواه|نیاز))?)(?!\w)")
_PARTS = re.compile(r"\s*[،,;/+]\s*|\s+(?=(?:و|یا)\s)")

# Spoons of saffron water are a pinch of saffron: the recipe's amount says nothing about what to buy.
_BLOOMED = re.compile(r"زعفران\s*(?:غلیظ\s*)?(?:دم|آب|حل|محلول|ساییده و دم)|(?:آب|محلول)\s*زعفران|\b(?:bloomed|brewed|steeped|dissolved)\b.*\bsaffron\b|\bsaffron\b.*\b(?:water|bloomed|brewed|steeped|dissolved)\b", re.IGNORECASE)

# What was done to it in the kitchen, besides what ingredients.py already leaves out
_DONE = re.compile(r"\b(?:(?:pre-?|par-?|hard[- ]?|soft[- ]?)?(?:cooked|boiled)|parboiled|steamed|leftover|day[- ]old|mashed|thawed|defrosted|washed|soaked|strained|squeezed|crumbled|torn|toasted and|"
                   r"well|lightly|very|cold|warm|hot|lukewarm|ripe|until \w+)\b(?!\s+(?:dog|sauce|chocolate|cross|smoked|cut|chilli|chili|paprika))", re.IGNORECASE)
_FOR = re.compile(r"\s+for\s+\w+ing\b.*$", re.IGNORECASE)  # oil for frying
_LOOSE = re.compile(r"^(?:and|or|of|the|a|an)\s+|\s+(?:and|or|of|in|with)$", re.IGNORECASE)


def _one(part: str) -> str:
    """The shop's name of one food in Persian, or nothing when the table doesn't have it."""
    found = list(_FOOD.finditer(part))
    if not found:
        return ""
    best = max(found, key=lambda m: len(m.group(1)))
    food, before = _ENGLISH[best.group(1)], part[:best.start()].split()
    last = before[-1] if before else ""
    if last in ("آب", "عصاره") and food in _JUICE:
        return _JUICE[food]
    if part.startswith("آب ") and best.start() > 0 and best.start() != 3:
        return "water"
    if last in _MADE and food != "eggs":
        one = food[:-3] + "y" if food.endswith("ies") else food[:-2] if food.endswith("oes") else food[:-1] if food.endswith("s") and not food.endswith("ss") else food
        return _MADE[last].format(food if last in ("کنسرو", "ترشی") else one)
    if _FROZEN.search(part):
        return f"frozen {food}"
    if _DRIED.search(part) and food in _DRY:
        return "dried herbs" if food == "fresh herbs" else f"dried {food}"
    return food


@lru_cache(maxsize=20_000)
def shop_name(name: str) -> str:
    """[name] without its amount, as it was read by ingredients.to_grocery."""
    if name.isascii() or not re.search(r"[\u0600-\u06ff]", name):
        bare = _DONE.sub(" ", _FOR.sub("", name))
        if _BLOOMED.search(name):
            bare = "saffron"
        for _ in range(3):
            bare = _LOOSE.sub("", re.sub(r"\s+", " ", bare).strip(" -–•*,.;:"))
        return bare or name
    text = re.sub(r"\([^)]*\)", " ", _MARKS.sub("", name))
    whole = _WHY.sub("", f" {fridge.plain(text)}").strip()
    if whole in _ENGLISH:
        return _ENGLISH[whole]
    foods: list[str] = []
    joint = " and "
    for part in _PARTS.split(text):
        words = _WHY.sub("", f" {fridge.plain(part)}").strip()
        if words.startswith("یا "):
            joint = " or "
        food = _one(re.sub(r"^(?:و|یا)\s+", "", words))
        if food and food not in foods:
            foods.append(food)
    if not foods:
        return name
    return ", ".join(foods[:-1]) + joint + foods[-1] if len(foods) > 1 else foods[0]


def aisle(name: str) -> str:
    """The aisle of something on the list, in either language."""
    shop = shop_name(name)
    if shop in _AISLES:
        return _AISLES[shop]
    first = re.split(r", | and | or ", shop)[0]
    return _AISLES.get(first) or categorize(shop)


def counted(line: GroceryLine) -> GroceryLine:
    """"۳ عدد تخم مرغ" is 3 eggs, not 3 pieces of eggs."""
    if line.unit == "piece" and not line.name.isascii():
        return GroceryLine(line.name, line.amount.split(" ")[0], None, line.quantity)
    return line


def to_buy(line: GroceryLine) -> GroceryLine:
    """A recipe's line as it goes on the list."""
    name = shop_name(line.name)
    if name == "saffron" and _BLOOMED.search(line.name.translate({0x200c: " "})):
        return GroceryLine(name, "", None, None)
    line = counted(line)
    return GroceryLine(name, line.amount, line.unit, line.quantity)


# The dishes on a list -----------------------------------------------------------------------------------------------

def dishes_of(item, title: str | None = None) -> list[dict]:
    """The recipes something on the list is for: [{"id", "title"}]. [title] is what the recipe it was added with is called,
    for what was added by a version that only kept the titles in one line."""
    try:
        kept = json.loads(item["recipes"] or "[]")
        if kept:
            return kept
    except (ValueError, TypeError):
        pass
    said = item["recipe_title"]
    if not said:
        return []
    if title and said.startswith(title):
        rest = said[len(title):].removeprefix(", ")
        return [{"id": item["recipe_id"], "title": title}] + [{"id": None, "title": t} for t in rest.split(", ") if t]
    if item["recipe_id"] and ", " not in said:
        return [{"id": item["recipe_id"], "title": said}]
    return [{"id": None, "title": t} for t in said.split(", ") if t]


def sure(dishes: list[dict], since: str) -> list[dict]:
    """Dishes of before 1.33 say only the recipe's number, which could be given to another recipe after the first was deleted.
    When the recipe with that number is older than the thing on the list ([since]), it's the one that was meant and gets its
    uid here. Otherwise nobody knows: then the dish keeps its name, and its number means nothing any more."""
    unsure = {int(d["id"]) for d in dishes if d["id"] and not d.get("uid")}
    if not unsure:
        return dishes
    uids = {row["id"]: row["uid"] for row in db.all_rows(
        f"SELECT id, uid FROM recipes WHERE id IN ({','.join(map(str, unsure))}) AND created_at < ?", (since,))}
    return [d if d.get("uid") or not d["id"] else {"id": d["id"], "title": d["title"], "uid": uids[d["id"]]} if d["id"] in uids
            else {"id": None, "title": d["title"]} for d in dishes]


def same_dish(one: dict, other: dict) -> bool:
    """For dishes that sure() has seen."""
    if one.get("uid") or other.get("uid"):
        return one.get("uid") == other.get("uid")
    return one["title"] == other["title"]


def with_dish(dishes: list[dict], recipe_id: int | None, title: str, uid: str = "") -> list[dict]:
    """All of them, however many: the page's filter for a dish goes by this."""
    new = {"id": recipe_id if uid else None, "title": title[:300], **({"uid": uid} if uid else {})}
    if not title or any(same_dish(d, new) for d in dishes):
        return dishes
    return [*dishes, new]


def titles(dishes: list[dict]) -> str:
    return ", ".join(d["title"] for d in dishes)[:300]


_TIDIED = "2"


def tidy_lists() -> None:
    """Once per version of this: what recipes put on the lists before names were made plain gets its name and aisle too, and
    doubles become one, whichever language or order they were added in. What was typed by hand or ticked stays as it is."""
    from .routes.groceries import _key

    done = db.one("SELECT value FROM settings WHERE key = 'groceries_plain'")
    if done is not None and done["value"] == _TIDIED:
        return
    changed = joined = 0
    with db.transaction():
        rows = db.all_rows("SELECT i.*, r.title AS now_title FROM grocery_items i LEFT JOIN recipes r ON r.id = i.recipe_id "
                           "WHERE i.checked = 0 AND i.recipe_title != '' ORDER BY i.id")
        there: dict[tuple, list[dict]] = {}
        for row in rows:
            if done is not None and not row["name"].isascii():
                continue  # the first time made all of them plain, so somebody wrote this since
            read = parse_ingredient(f"{row['amount']} x") if row["amount"] else None
            new = to_buy(GroceryLine(row["name"], row["amount"], read.unit if read else None, read.low if read else None))
            dishes = sure(dishes_of(row, row["now_title"]), row["created_at"])
            place = aisle(new.name) if new.name != row["name"] or row["category"] == "Other" else row["category"]
            same = there.setdefault((row["list_id"], _key(new.name) or new.name.lower()), [])
            for first in same:
                total = merge_amounts(first["amount"], new)
                if total is None:
                    continue
                for dish in dishes:
                    first["dishes"] = with_dish(first["dishes"], dish["id"], dish["title"], dish.get("uid", ""))
                first["amount"] = total
                first["name"] = min(first["name"], new.name, key=lambda name: (len(name), name))
                first["category"] = place if first["category"] == "Other" else first["category"]
                db.execute("DELETE FROM grocery_items WHERE id = ?", (row["id"],))
                joined += 1
                break
            else:
                same.append({"id": row["id"], "name": new.name, "amount": new.amount, "category": place, "dishes": dishes})
            changed += new.name != row["name"] or place != row["category"]
        for one in (one for same in there.values() for one in same):
            db.execute("UPDATE grocery_items SET name = ?, amount = ?, category = ?, recipes = ?, recipe_title = ? WHERE id = ?",
                       (one["name"][:200], one["amount"][:60], one["category"], json.dumps(one["dishes"], ensure_ascii=False), titles(one["dishes"]), one["id"]))
        db.execute("INSERT INTO settings (key, value) VALUES ('groceries_plain', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (_TIDIED,))
        db.execute("UPDATE grocery_lists SET updated_at = ?", (db.now(),))
    if changed or joined:
        log.info("Tidied the grocery lists: %s thing(s) have their plain name or aisle now, %s were on a list twice", changed, joined)
