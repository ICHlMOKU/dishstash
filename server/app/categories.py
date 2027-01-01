"""Which kind of dish a recipe is (rice, kebab, pizza, sauce, bread…), worked out by itself.

The AI that reads a new recipe says it too. Without an AI the title decides ("Pizza sauce" is a sauce, "Chicken pasta"
is pasta, "کباب کوبیده با برنج" is a kebab), then, if the title gives nothing away, the main ingredient. Recipes the
title didn't settle are shown to the AI later, many at once, when there is one. What a person picks always stays.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import unicodedata

from . import ai_providers, db, diets, quota, settings

log = logging.getLogger("dishstash.categories")

# In the order the AI reads them; the app has their names and pictures too.
NAMES = {
    "rice": "Rice", "kebab": "Kebabs", "stew": "Stews & curries", "soup": "Soups", "pizza": "Pizza",
    "pasta": "Pasta & noodles", "burger": "Burgers & sandwiches", "bread": "Breads", "sauce": "Sauces & dips",
    "salad": "Salads", "chicken": "Chicken", "meat": "Meat", "seafood": "Fish & seafood", "egg": "Eggs & breakfast",
    "vegetable": "Vegetables", "snack": "Starters & snacks", "dessert": "Cakes & sweets", "drink": "Drinks",
    "pickle": "Pickles & jams", "other": "Other",
}

GUIDE = """rice: rice dishes (polo, tahchin, pilaf, biryani, risotto, fried rice)
kebab: kebabs and anything grilled on skewers (koobideh, joojeh, souvlaki, doner, shawarma)
stew: stews and curries (khoresh, ghormeh sabzi, gheymeh, butter chicken, goulash)
soup: soups, ash, broth
pizza: pizza, its dough too
pasta: pasta, noodles, lasagne
burger: burgers, sandwiches, wraps, tacos
bread: breads, flatbreads, buns, savoury dough
sauce: a recipe FOR a sauce, dip, dressing, marinade or spice mix, not a dish that has a sauce on it
salad: salads
chicken: chicken or turkey dishes that fit none of the above
meat: beef, lamb, sausage, meatballs, cutlets that fit none of the above
seafood: fish and seafood
egg: eggs, omelettes, kuku, pancakes, breakfast
vegetable: vegetable and bean dishes
snack: starters, snacks, fried bites, pastries that aren't sweet
dessert: cakes, biscuits, sweets, ice cream, sweet breads such as banana bread
drink: drinks, smoothies, syrups to drink
pickle: pickles, torshi, jams, preserves
other: nothing above fits"""

FIELD = {"type": "string", "enum": list(NAMES)}  # added to what the AI fills in for a new recipe
RULE = "- category: the kind of dish, one of:\n" + "\n".join(f"  {line}" for line in GUIDE.splitlines())

# Titles -----------------------------------------------------------------------------------------------------------

_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "\u200c": " ", "\u200f": " ", "’": "'"})


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_LETTERS).lower()
    # Arabic vowel marks, and accents: gâteau and gateau are one word
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c) or c == "\u0653")
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", text)).strip()


def _find(words: str) -> re.Pattern:
    """Whole words only, with their plurals: "rice" isn't in "price"."""
    options = "|".join(re.escape(_plain(w)) for w in words.split(","))
    return re.compile(rf"(?<!\w)(?:{options})(?:s|es|ی| ی| ها| های|ها|های)?(?!\w)")


# Looked for in this order in the title. The first few lines are names that would otherwise be taken for another kind.
_TITLES = [(kind, _find(words)) for kind, words in [
    ("dessert", "banana bread,zucchini bread,pumpkin bread,gingerbread,shortbread,rice pudding,sticky rice,fairy bread,bread pudding,"
                "ice cream,cream puff,cinnamon roll,cinnamon bun,rice krispie,sweet pizza,apple pie,pumpkin pie,cheesecake,"
                "شیر برنج,شله زرد,نان خامه ای,نون خامه ای,نان برنجی,نان نخودچی,نون برنجی,پای سیب,ژله"),
    ("chicken", "garlic butter chicken,lemon butter chicken,chicken pie,chicken pot pie,turkey pie,poulet roti"),
    ("stew", "تاس کباب"),
    ("bread", "yorkshire pudding,english muffin,potato bread,coffee bread"),
    ("seafood", "fish cake,crab cake,fishcake,fish finger,fish and chips,fish pie,tuna steak"),
    ("snack", "rice cake,sausage roll,spring roll,egg roll,rice paper roll,summer roll,garlic knot,potato cake,hash brown,pizza roll,"
              "pizza pocket,meat pie,samosa,sambousek,sambusa,borek,burek,empanada,pakora,arancini,nacho,popcorn,"
              "سمبوسه,پیراشکی,بورک"),
    ("meat", "beef pie,steak pie,steak and kidney pie,black pudding,shepherd's pie,shepherds pie,cottage pie,meatloaf,meat loaf,rice stuffed,salisbury steak"),
    ("egg", "french toast,egg muffin,breakfast burrito,pancake,crepe,waffle,egg salad"),
    ("vegetable", "stuffed pepper,stuffed capsicum,cabbage roll,cauliflower rice,cauliflower steak,دلمه"),
    ("pickle", "pickle,pickled,jam,marmalade,chutney,kimchi,sauerkraut,preserve,relish,torshi,ترشی,مربا,شوری,خیارشور,خیار شور,"
               "لیته,مارمالاد,confiture,mermelada"),
    ("drink", "smoothie,juice,lemonade,cocktail,mocktail,milkshake,shake,latte,iced tea,iced coffee,hot chocolate,lassi,doogh,"
              "sharbat,sekanjabin,شربت,اسموتی,دمنوش,آبمیوه,میلک شیک,دوغ,سکنجبین,لیموناد,نوشیدنی"),
    ("burger", "burger,cheeseburger,hamburger,sandwich,toastie,sub,wrap,taco,burrito,quesadilla,panini,hot dog,bagel,"
               "banh mi,sloppy joe,همبرگر,برگر,ساندویچ,هات داگ,تاکو,بوریتو"),
    ("sauce", "sauce,dip,dressing,marinade,gravy,pesto,hummus,houmous,guacamole,mayonnaise,mayo,aioli,ketchup,salsa,tzatziki,"
              "vinaigrette,seasoning,spice mix,spice rub,rub,toum,tahini,chimichurri,ganoush,baba ganoush,mast o khiar,"
              "سس,دیپ,حمص,پستو,مایونز,کچاپ,ماست و خیار,ماست خیار,ماست موسیر,ادویه,چاشنی,sosse,soße,salsas"),
    ("salad", "salad,slaw,coleslaw,tabbouleh,tabouli,fattoush,سالاد,ensalada,salade,salat,insalata,salata,سلطه"),
    ("soup", "soup,broth,chowder,bisque,ramen,pho,laksa,ash reshteh,aash,ash e,abgoosht,dizi,haleem,halim,minestrone,gazpacho,"
             "سوپ,آش,حلیم,آبگوشت,دیزی,اشکنه,sopa,soupe,suppe,zuppa,corba,شوربه"),
    ("pizza", "pizza,calzone,پیتزا,پیزا"),
    ("pasta", "pasta,spaghetti,lasagna,lasagne,macaroni,mac and cheese,mac n cheese,noodle,fettuccine,fettuccini,linguine,penne,"
              "rigatoni,gnocchi,ravioli,tortellini,carbonara,alfredo,bolognese,pad thai,chow mein,lo mein,orzo,ziti,tagliatelle,"
              "ماکارونی,پاستا,اسپاگتی,لازانیا,نودل,رشته پلویی,پنه,nudeln,معکرونه"),
    ("kebab", "kebab,kabab,kabob,kebob,koobideh,kubideh,joojeh,jujeh,barg,chenjeh,shashlik,souvlaki,satay,skewer,doner,shawarma,"
              "gyros,adana,kofta kebab,yakitori,brochette,shish,کباب,کوبیده,جوجه,چنجه,شیشلیک,کنجه,دنر,شاورما,کبابی"),
    ("stew", "stew,curry,casserole,goulash,tagine,ghormeh sabzi,ghormeh,gheymeh,fesenjan,fesenjoon,khoresh,khoresht,korma,"
             "tikka masala,butter chicken,vindaloo,rendang,chili con carne,chilli con carne,stroganoff,massaman,dal,dhal,daal,"
             "bourguignon,خورش,خورشت,قورمه سبزی,قرمه سبزی,قیمه,فسنجان,فسنجون,مسما,کاری,بیف استروگانف,تاس کباب,guiso,ragout,eintopf"),
    ("rice", "rice,pilaf,pilau,polo,polow,biryani,risotto,paella,tahchin,tahdig,kateh,jollof,nasi goreng,congee,onigiri,sushi,"
             "پلو,چلو,برنج,کته,ته چین,ته دیگ,دمی,استانبولی,ریزوتو,بریانی,باقالی پلو,arroz,riz,reis,riso"),
    ("dessert", "cake,cupcake,cookie,biscuit,brownie,blondie,tart,pie,pudding,muffin,donut,doughnut,macaron,macaroon,fudge,truffle,"
                "tiramisu,baklava,halva,custard,mousse,gelato,sorbet,crumble,cobbler,pavlova,trifle,scone,eclair,churro,"
                "chocolate,dessert,sweets,candy,caramel,granola bar,energy ball,bliss ball,panna cotta,creme brulee,sholeh zard,"
                "کیک,شیرینی,دسر,حلوا,بستنی,کوکی,باقلوا,مسقطی,رولت,تارت,براونی,تیرامیسو,کرم کارامل,شکلات,زولبیا,بامیه,کاپ کیک,"
                "قطاب,سوهان,فرنی,پودینگ,ترافل,پنکیک شکلاتی,gateau,kuchen,torta,pastel,postre,tarta,tarte,dolce"),
    ("bread", "bread,flatbread,naan,pita,focaccia,baguette,ciabatta,sourdough,bun,roll,brioche,tortilla,roti,chapati,barbari,"
              "sangak,lavash,bagels,pretzel,dough,loaf,croissant,نان,نون,بربری,سنگک,لواش,تافتون,خمیر,باگت,کماج,pain,brot,pane,خبز"),
    ("egg", "omelette,omelet,frittata,kuku,kookoo,shakshuka,scrambled egg,egg,quiche,porridge,oatmeal,oats,granola,breakfast,"
            "کوکو,املت,نیمرو,تخم مرغ,شکشوکه,نرگسی,خاگینه,پنکیک,صبحانه,جو دوسر"),
    ("seafood", "fish,salmon,tuna,cod,barramundi,snapper,trout,prawn,shrimp,crab,lobster,squid,calamari,octopus,mussel,scallop,"
                "oyster,seafood,sardine,mackerel,ماهی,میگو,سالمون,قزل آلا,تن ماهی,خرچنگ,pescado,poisson,fisch,pesce,سمک"),
    ("snack", "nugget,fries,chips,wedges,croquette,cutlet bites,dumpling,gyoza,dim sum,falafel,bites,cracker,"
              "فلافل,ناگت,سیب زمینی سرخ کرده,چیپس,فینگر فود"),
    ("chicken", "chicken,wings,turkey,duck,schnitzel,مرغ,بوقلمون,اردک,اکبر جوجه,شنیسل,pollo,poulet,huhn,hahnchen,دجاج,tavuk"),
    ("meat", "beef,lamb,steak,pork,veal,brisket,ribs,rib,roast beef,meatball,mince,sausage,bacon,ham,tongue,shank,goat,kofta,kofte,"
             "koofteh,kotlet,cutlet,shami,liver,گوشت,ماهیچه,کوفته,کتلت,شامی,زبان,جگر,استیک,سوسیس,گردن,دنده,راسته,فیله,بریان,"
             "کله پاچه,carne,viande,fleisch,لحم"),
    ("vegetable", "vegetable,veggie,eggplant,aubergine,mushroom,broccoli,cauliflower,potato,potatoes,spinach,bean,lentil,chickpea,"
                  "tofu,zucchini,cabbage,carrot,corn,asparagus,pumpkin,brussels sprout,ratatouille,mirza ghasemi,kashk e bademjan,"
                  "kashke bademjan,بادمجان,میرزا قاسمی,قارچ,سیب زمینی,لوبیا,عدسی,عدس,کدو,سبزیجات,اسفناج,گل کلم,کلم,خوراک سبزیجات,بلال"),
    ("drink", "coffee,espresso,tea,قهوه,چای"),
]]

# "Steak with mushroom sauce" is about the steak: what comes after these is on the side.
_SIDE = re.compile(r"(?<!\w)(?:with|in|on|over|served|topped|and a side of|without|for|"
                   r"با|همراه|در|بدون|برای|mit|con|avec|au|aux|all)(?!\w)")


def _in_words(text: str) -> str | None:
    return next((kind for kind, words in _TITLES if words.search(text)), None)


def from_title(title: str) -> str | None:
    text = _plain(title)
    main = _SIDE.split(text, maxsplit=1)[0].strip()
    return (_in_words(main) if main else None) or _in_words(text)


_MAIN_FOODS = ("pasta", "rice", "seafood", "chicken", "meat", "egg", "vegetable")


def from_ingredients(ingredients: list[dict]) -> str | None:
    """The first main food among the ingredients: recipes list what they are about first."""
    lines = [_plain(str(item.get("text", ""))) for item in ingredients[:12] if isinstance(item, dict)]
    # stock, sauce and oil are named after foods the dish isn't about
    lines = [line for line in lines if not re.search(r"(?<!\w)(?:stock|broth|sauce|oil|powder|flour|vinegar|noodle soup|عصاره|روغن|پودر|سس|آرد)(?!\w)", line)]
    for wanted in (("pasta", "seafood", "chicken", "meat"), ("rice", "egg", "vegetable")):
        for line in lines:
            for kind, words in _TITLES:
                if kind in wanted and kind in _MAIN_FOODS and words.search(line):
                    return kind
    return None


def work_out(title: str, ingredients: list[dict], said: str | None = None) -> tuple[str, str]:
    """The category and what it rests on: "ai" (what the AI said), "title", or "guess"."""
    if said in NAMES and said != "other":
        return said, "ai"
    found = from_title(title)
    if found:
        return found, "title"
    if said in NAMES:
        return said, "ai"
    return from_ingredients(ingredients) or "other", "guess"


# Asking the AI about recipes that are already saved ---------------------------------------------------------------

SCHEMA = {
    "type": "object",
    "properties": {"recipes": {"type": "array", "items": {
        "type": "object",
        "properties": {"number": {"type": "integer"}, "category": FIELD, "diets": diets.FIELD, "foods": {"type": "array", "items": {
            "type": "object", "properties": {"line": {"type": "integer"}, "english": {"type": "string"}}, "required": ["line", "english"]}}},
        "required": ["number", "category", "diets", "foods"],
    }}},
    "required": ["recipes"],
}
ai_providers.purpose(SCHEMA, "sorting recipes into categories and diets")

PROMPT = """Sort these recipes by the kind of dish, and say which diets each one fits. They can be in any language. For \
each number give:
{category}
{diets}
- foods: only for a recipe with "IN ENGLISH:" after it: for each line numbered there its number, and the \
line in plain English with its amount, naming the food itself ("750 g beef leg", "1 red bell pepper", "2 tsp paprika powder"). \
For the others an empty list.

RECIPES:
{recipes}
"""
AT_ONCE = 20
FOODS_AT_ONCE = 80  # lines to put in English in one answer, which can only be so long
_UNCLEAR = "(category_from = 'guess' OR diets_from = 'unclear')"


def ask(rows) -> int:
    """Asks the AI about these recipes and keeps its answers. How many it answered."""
    done, some, much = 0, [], 0
    for row in rows:
        # said in English, the ingredients of a recipe in another language say which diets it fits
        foods = [] if row["diets_from"] == "you" else diets.unknown(row)[:FOODS_AT_ONCE]
        if some and foods and much + len(foods) > FOODS_AT_ONCE:
            done, some, much = done + _ask(some), [], 0
        some.append((row, foods))
        much += len(foods)
    return done + (_ask(some) if some else 0)


def _ask(asked: list[tuple]) -> int:
    from . import ai  # which itself asks for a category with every new recipe

    rows, lines = [row for row, _ in asked], []
    for number, (row, strange) in enumerate(asked, start=1):
        foods = "; ".join(str(i.get("text", ""))[:70] for i in json.loads(row["ingredients"] or "[]")[:40])
        to_say = " IN ENGLISH: " + " ".join(f"{i}) {' '.join(line.split())[:100]}" for i, line in enumerate(strange, start=1)) if strange else ""
        lines.append(f"{number}. {row['title'][:120]} ({foods}){to_say}")
    data = ai._chat(PROMPT.format(category=RULE, diets=diets.RULE, recipes="\n".join(lines)), SCHEMA, timeout=180.0)
    done = 0
    for item in data.get("recipes") or []:
        try:
            number, kind, fits = int(item.get("number")), item.get("category"), item.get("diets")
        except (TypeError, ValueError, AttributeError):
            continue
        if not 1 <= number <= len(rows):
            continue
        recipe_id, uid, changed = rows[number - 1]["id"], rows[number - 1]["uid"], 0
        # only what is still unclear: the person may have picked meanwhile, or changed the ingredients
        if kind in NAMES:
            changed += db.execute("UPDATE recipes SET category = ?, category_from = 'ai' WHERE id = ? AND uid = ? AND category_from = 'guess'",
                                  (kind, recipe_id, uid)).rowcount
        if isinstance(fits, list):
            foods = _foods(item.get("foods"), asked[number - 1][1])
            changed += db.execute("UPDATE recipes SET diets_ai = ?, diets_foods = coalesce(?, diets_foods) WHERE id = ? AND uid = ? AND diets_from = 'unclear' AND ingredients = ?",
                                  (json.dumps(diets.valid(fits)), foods, recipe_id, uid, rows[number - 1]["ingredients"])).rowcount
        diets.refresh(recipe_id)  # the kind of dish has a say in its diets too
        done += bool(changed)
    return done


def _foods(said, lines: list[str]) -> str | None:
    """What each of these lines is in English; empty for one the AI left out, so it isn't asked about again and again."""
    found = dict.fromkeys(lines, "")
    for item in said if isinstance(said, list) else []:
        try:
            number, text = int(item.get("line")), " ".join(str(item.get("english") or "").split())
        except (TypeError, ValueError, AttributeError):
            continue
        if 1 <= number <= len(lines):
            found[lines[number - 1]] = text[:200]
    return json.dumps(found, ensure_ascii=False) if lines else None


def sort_saved() -> None:
    """At start: every recipe without a category gets one, and the unclear ones are shown to their owner's AI."""
    rows = db.all_rows("SELECT id, title, ingredients FROM recipes WHERE category = ''")
    for row in rows:
        kind, how = work_out(row["title"], json.loads(row["ingredients"] or "[]"))
        db.execute("UPDATE recipes SET category = ?, category_from = ? WHERE id = ? AND category = ''", (kind, how, row["id"]))
    if rows:
        log.info("Sorted %s saved recipes into categories by their titles", len(rows))
    # every time, as a newer version can know better; what people picked stays
    changed = []
    for row in db.all_rows("SELECT id, title, diets FROM recipes WHERE diets_from != 'you'"):
        diets.refresh(row["id"])
        now = db.one("SELECT diets FROM recipes WHERE id = ?", (row["id"],))
        if now and now["diets"] != row["diets"]:
            changed.append(f"\"{row['title'][:60]}\": {diets.words(now['diets']) or 'none'} (was {diets.words(row['diets']) or 'none'})")
    # what the AI said before there were more diets says nothing about the new ones, so it's asked once more
    known = ",".join(diets.NAMES)
    if settings.get("diets_known") != known:
        db.execute("UPDATE recipes SET diets_from = 'unclear' WHERE diets_from = 'ai'")
        settings.put("diets_known", known)
    if changed:
        log.info("Worked out the diets of %s again\n%s", f"{len(changed)} saved recipes" if len(changed) > 1 else "a saved recipe", "\n".join(changed[:40]))
    for owner in db.all_rows(f"SELECT DISTINCT owner_id FROM recipes WHERE {_UNCLEAR}"):
        _ask_for(owner["owner_id"])


def ask_about(recipe_id: int) -> bool:
    """A recipe just saved that its title and ingredients left unclear: the AI has a look, when there is one."""
    row = db.one(f"SELECT * FROM recipes WHERE id = ? AND {_UNCLEAR}", (recipe_id,))
    if row is None or not ai_providers.active() or not quota.ai_ok():
        return False
    try:
        ask([row])
    except ai_providers.AIUnavailable as exc:
        log.warning("Couldn't ask an AI about the category and diets of recipe %s: %s", recipe_id, exc)
        return False
    return True


def _ask_for(user_id: int) -> None:
    last = 0  # each recipe is asked about once: one the AI leaves out isn't asked about again and again
    with ai_providers.acting_for(user_id):
        while ai_providers.active():
            rows = db.all_rows(f"SELECT * FROM recipes WHERE owner_id = ? AND id > ? AND {_UNCLEAR} "
                               "ORDER BY id LIMIT ?", (user_id, last, AT_ONCE))
            if not rows:
                return
            last, day = rows[-1]["id"], quota.today()
            if quota.take_ai(user_id, day, "sorting"):
                return
            try:
                done = ask(rows)
            except BaseException as exc:
                quota.give_back_ai(user_id, day, "sorting")
                if not isinstance(exc, ai_providers.AIUnavailable):
                    raise
                log.warning("Couldn't ask an AI about %s unclear recipes; they stay as they are for now: %s", len(rows), exc)
                return
            log.info("The AI sorted %s of %s unclear recipes into categories and diets", done, len(rows))
            if not done:
                return


_asking = threading.Lock()


def start(user_id: int | None = None) -> None:
    """Sorts in the background: everything there is, or only what one person just wrote or changed."""
    if user_id is not None and not db.one(f"SELECT 1 FROM recipes WHERE owner_id = ? AND {_UNCLEAR}", (user_id,)):
        return

    def run():
        try:
            with _asking:  # one at a time, so no recipe is asked about twice
                if user_id is None:
                    sort_saved()
                else:
                    _ask_for(user_id)
        except db.Restored:  # a restore begins it anew for what is there then
            raise
        except Exception:  # sorting must never keep the server from working
            log.exception("Sorting the saved recipes failed")
        finally:
            db.reset_connection()

    threading.Thread(target=db.belonging(run), name="categories", daemon=True).start()
