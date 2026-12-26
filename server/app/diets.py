"""Which diets a recipe fits: carnivore, keto, low carb, high protein, vegetarian, vegan, gluten free, dairy free.

Unlike a category there can be several. What decides, in this order:
1. What the person picked, which nothing changes afterwards.
2. The ingredients: every food this file knows says what it is (meat, dairy, gluten, starch…). When every line is known
   that settles it, without an AI.
3. With lines it doesn't know, the AI's answer, but never against a line it does know: a recipe with chicken isn't
   vegetarian, whatever the AI said.
Carbs and protein come from the nutrition estimate once there is one, as amounts matter: a teaspoon of sugar in a pot
of stew is still keto.
"""

from __future__ import annotations

import json
import re

from . import db, fridge

NAMES = {
    "carnivore": "Carnivore", "keto": "Keto", "low_carb": "Low carb", "high_protein": "High protein",
    "mediterranean": "Mediterranean", "vegetarian": "Vegetarian", "vegan": "Vegan", "gluten_free": "Gluten free", "dairy_free": "Dairy free",
}

KETO_CARBS = 10  # grams per serving, without the fiber
LOW_CARBS = 25
MUCH_PROTEIN = 30
# With flour, sugar or rice in it, few grams can just mean a small piece (one garlic bread ball has 10 g), so there the
# carbs may also only be this share of the calories.
KETO_SHARE = 0.10
LOW_SHARE = 0.26

# These are made of dough, pasta or rice. With none among the ingredients the recipe came in without it (seen 27 Dec: a
# garlic bread with only its topping would be keto and gluten free), so nothing is said about carbs or gluten.
_DOUGH = {"bread", "pizza", "pasta", "rice"}
_INSTEAD = re.compile(r"almond (?:flour|meal)|coconut flour|psyllium|cauliflower|zucchini|courgette|shirataki|konjac|"
                      r"(?:آرد|پودر) (?:بادام|نارگیل)|پسیلیوم|گل کلم|کدو|\bketo\b|کتو|low[- ]carb|gluten[- ]?free")

GUIDE = f"""carnivore: only animal foods (meat, fish, eggs, butter, cheese) and salt or dry spices; no plants at all
keto: about {KETO_CARBS} g of carbs or less per serving; no flour, sugar, rice, pasta, potato, bread or beans
low_carb: about {LOW_CARBS} g of carbs or less per serving
high_protein: {MUCH_PROTEIN} g of protein or more per serving
mediterranean: vegetables with olive oil, fish, beans or nuts; chicken, eggs, yoghurt, cheese, bread and rice are fine; no \
red or processed meat, butter, cream or added sugar
vegetarian: no meat, poultry, fish, or stock made from them
vegan: vegetarian, and no dairy, eggs or honey
gluten_free: no wheat, barley or rye, nor soy sauce, breadcrumbs or other foods made with them
dairy_free: no milk, butter, cheese, yoghurt or cream"""

FIELD = {"type": "array", "items": {"type": "string", "enum": list(NAMES)}}
RULE = ("- diets: every diet ALL the ingredients fit, or an empty list. Leave a diet out when you aren't sure. From:\n"
        + "\n".join(f"  {line}" for line in GUIDE.splitlines()))

# What foods are. m meat, f fish, d dairy, e egg, h honey, g gluten, c starch or sugar, p any other plant food.
# Salt, water and dry spices are nothing in particular: they fit every diet.
_FOODS = {
    "m": "chicken,beef,lamb,mutton,goat,pork,veal,turkey,duck,meat,steak,mince,bacon,ham,prosciutto,pancetta,chorizo,salami,"
         "pepperoni,liver,kidney,tongue,oxtail,shank,brisket,rib,tallow,lard,suet,duck fat,bone broth,chicken stock,beef stock,"
         "chicken broth,beef broth,chicken bouillon,gelatin,gelatine,bone,marrow,quail,rabbit,venison,kangaroo,"
         "مرغ,گوشت,گوسفندی,گوساله,گوسفند,بوقلمون,اردک,ماهیچه,زبان,جگر,دنبه,قلم,استخوان,ژامبون,چرخ کرده,چرخکرده,راسته,فیله,"
         "بلدرچین,ژلاتین,آب مرغ,عصاره مرغ,عصاره گوشت,سینه مرغ,ران مرغ,کتف,بال مرغ,کله پاچه,دل و جگر",
    "mg": "sausage,meatball,nugget,sausage meat,سوسیس,کالباس,ناگت",
    "f": "fish,salmon,tuna,cod,barramundi,snapper,trout,sardine,mackerel,anchovy,prawn,shrimp,crab,lobster,squid,calamari,"
         "octopus,mussel,clam,scallop,oyster,roe,caviar,fish sauce,shrimp paste,fish stock,herring,basa,"
         "ماهی,میگو,تن ماهی,سالمون,قزل آلا,خرچنگ,خاویار,شیر ماهی",
    "fg": "oyster sauce,worcestershire,worcestershire sauce,crab stick,fish finger",
    "d": "milk,butter,cheese,cream,yoghurt,yogurt,ghee,parmesan,mozzarella,cheddar,feta,ricotta,mascarpone,buttermilk,labneh,"
         "halloumi,paneer,sour cream,cream cheese,creme fraiche,whey,kashk,gruyere,brie,haloumi,cottage cheese,milk powder,"
         "whipped cream,heavy cream,thickened cream,double cream,parmigiano,pecorino,doogh,quark,skyr,kefir,"
         "شیر,کره,پنیر,خامه,ماست,کشک,دوغ,سرشیر,پنیر پیتزا,روغن حیوانی,روغن کرمانشاهی,ماست یونانی,ماست چکیده,شیر خشک,قره قروت",
    "dc": "condensed milk,ice cream,custard,dulce de leche,milk chocolate,شیر عسلی,بستنی",
    "e": "egg,egg yolk,egg white,mayonnaise,mayo,aioli,تخم مرغ,زرده,سفیده,زرده تخم مرغ,سفیده تخم مرغ,سس مایونز,مایونز",
    "eg": "egg noodle,egg pasta",
    "hc": "honey,عسل",
    "gc": "flour,bread,breadcrumb,bread crumb,panko,pasta,spaghetti,macaroni,noodle,lasagna,lasagne,penne,fettuccine,linguine,"
          "couscous,bulgur,semolina,barley,rye,wheat,filo,phyllo,puff pastry,pastry,pita,naan,lavash,baguette,burger bun,bun,"
          "cracker,biscuit,cookie,cake,crouton,beer,malt,hoisin,hoisin sauce,teriyaki,teriyaki sauce,oat,oatmeal,rolled oat,"
          "plain flour,all purpose flour,self raising flour,wholemeal flour,ramen,udon,tortilla,flour tortilla,ladyfinger,"
          "آرد,ارد,نان,نون,باگت,ساندویچی,پیتا,تافتون,بربری,سنگک,آرد نان,نان باگت,نون باگت,خمیر پیتزا,هزارلا,خمیر هزارلا,رشته,ماکارونی,اسپاگتی,پاستا,بلغور,جو,گندم,خمیر,پودر سوخاری,آرد سوخاری,سمولینا,بیسکویت,کیک,نودل,لواش,خمیر یوفکا,"
          "رشته آشی,رشته پلویی,نان تست,نان پیتا,جو پرک,جو دوسر,آرد گندم,آرد سفید",
    "g": "soy sauce,seitan,miso,stout,سس سویا,سویا سس",
    "c": "sugar,rice,potato,sweet potato,corn,cornstarch,corn starch,cornflour,starch,bean,kidney bean,black bean,lentil,chickpea,"
         "split pea,quinoa,maple syrup,golden syrup,syrup,molasses,date,banana,jam,raisin,sultana,rice flour,rice noodle,"
         "tapioca,polenta,cornmeal,corn tortilla,ketchup,tomato sauce ketchup,barbecue sauce,bbq sauce,sweet chilli sauce,"
         "sweet chili sauce,agave,brown sugar,icing sugar,caster sugar,powdered sugar,pomegranate molasses,juice,"
         "orange juice,apple juice,mango,grape,pineapple,dried fruit,dried apricot,fig,parsnip,pumpkin,plantain,cassava,"
         "chocolate,dark chocolate,chocolate chip,caramel,soda,cola,basmati,jasmine rice,basmati rice,arborio,potato starch,"
         "baked bean,butter bean,white bean,pinto bean,cannellini,broad bean,edamame,hummus,barberry,barberries,"
         "شکر,برنج,سیب زمینی,ذرت,نشاسته,لوبیا,لوبیا قرمز,لوبیا چیتی,عدس,نخود,لپه,ماش,باقالی,باقلا,خرما,موز,کشمش,مویز,رب انار,"
         "شکر قهوه ای,پودر قند,قند,شیره,شیره انگور,شربت,کچاپ,سس کچاپ,سس گوجه,زرشک,آلو,آلو بخارا,انجیر,انار,کدو حلوایی,شکلات,نبات,"
         "سیب زمینی شیرین,آرد برنج,آرد ذرت,آرد نخودچی,آرد نخود",
    "p": "butter lettuce,onion,garlic,tomato,tomato paste,tomato puree,crushed tomato,passata,carrot,capsicum,bell pepper,chilli,chili,jalapeno,"
         "cucumber,lettuce,spinach,kale,rocket,cabbage,cauliflower,broccoli,celery,leek,shallot,spring onion,scallion,mushroom,"
         "eggplant,aubergine,zucchini,courgette,pea,green pea,green bean,asparagus,avocado,olive,caper,pickle,gherkin,radish,"
         "beetroot,turnip,fennel,parsley,coriander,cilantro,basil,mint,dill,chive,thyme,rosemary,tarragon,fenugreek,lemon,lime,"
         "lemon juice,lime juice,lemon zest,orange,orange zest,apple,strawberry,blueberry,raspberry,cherry,berry,pear,peach,"
         "ginger,ginger root,lemongrass,tofu,tempeh,coconut,coconut milk,coconut cream,coconut oil,almond,almond flour,almond milk,"
         "almond meal,walnut,pistachio,cashew,peanut,peanut butter,almond butter,hazelnut,pine nut,pecan,macadamia,sesame seed,"
         "sesame,tahini,chia,chia seed,flaxseed,sunflower seed,pumpkin seed,cocoa,cocoa powder,cocoa butter,oil,olive oil,"
         "vegetable oil,canola oil,sesame oil,sunflower oil,peanut oil,vinegar,rice vinegar,white vinegar,balsamic vinegar,"
         "apple cider vinegar,mustard,dijon mustard,dijon,vegetable stock,vegetable broth,wine,red wine,white wine,harissa,sriracha,"
         "hot sauce,tabasco,rose water,rosewater,seaweed,nori,sauerkraut,kimchi,artichoke,okra,bean sprout,watercress,salad,herb,"
         "fresh herb,soy milk,oat milk,coconut water,tamari,dried lime,vegetable,psyllium,xanthan gum,erythritol,stevia,margarine,"
         "coconut flour,coconut yoghurt,coconut yogurt,coconut sugar,vine leaf,tamarind,"
         "پیاز,سیر,گوجه,گوجه فرنگی,رب,رب گوجه,رب گوجه فرنگی,هویج,فلفل دلمه,فلفل دلمه ای,فلفل سبز,فلفل قرمز تازه,فلفل تند,خیار,"
         "کاهو,اسفناج,کلم,گل کلم,بروکلی,کلم بروکلی,کرفس,تره,پیازچه,قارچ,بادمجان,کدو,کدو سبز,نخود فرنگی,لوبیا سبز,زیتون,خیارشور,"
         "خیار شور,ترب,تربچه,چغندر,شلغم,جعفری,گشنیز,ریحان,نعنا,نعناع,شوید,شنبلیله,ترخون,مرزه,سبزی,سبزی قورمه,سبزی خوردن,لیمو,"
         "لیمو ترش,لیموترش,آبلیمو,آب لیمو,لیمو عمانی,لیمو امانی,پرتقال,آب نارنج,نارنج,سیب,توت فرنگی,آلبالو,زنجبیل تازه,نارگیل,شیر نارگیل,بادام,"
         "گردو,پسته,فندق,بادام زمینی,کره بادام زمینی,کنجد,ارده,روغن,روغن زیتون,روغن مایع,روغن کنجد,روغن نارگیل,روغن سرخ کردنی,سرکه,"
         "سرکه بالزامیک,سس خردل,خردل,گلاب,برگ مو,برگ کلم,تمبر هندی,غوره,آبغوره,آب غوره,خلال بادام,خلال پسته,شیر بادام,پودر کاکائو,کاکائو",
    "": "salt,water,ice,pepper,black pepper,white pepper,cumin,turmeric,paprika,smoked paprika,cinnamon,cardamom,clove,nutmeg,saffron,"
        "oregano,bay leaf,sumac,curry powder,garam masala,garlic powder,onion powder,chilli powder,chili powder,chilli flake,"
        "chili flake,red pepper flake,cayenne,cayenne pepper,mustard powder,ground ginger,ginger powder,allspice,star anise,"
        "coriander seed,ground coriander,cumin seed,baking powder,baking soda,bicarb soda,bicarbonate of soda,yeast,dry yeast,"
        "instant yeast,vanilla,vanilla extract,vanilla essence,seasoning,spice,italian seasoning,mixed spice,dried oregano,"
        "dried thyme,dried basil,dried parsley,dried mint,dried dill,za atar,zaatar,ras el hanout,cream of tartar,food colouring,"
        "food coloring,msg,peppercorn,liquid smoke,toothpick,skewer,"
        "نمک,آب,یخ,فلفل,فلفل سیاه,فلفل قرمز,زردچوبه,دارچین,هل,زعفران,زعفران دم کرده,پاپریکا,زیره,سماق,ادویه,پودر سیر,پودر پیاز,آویشن,"
        "برگ بو,جوز هندی,میخک,بیکینگ پودر,بکینگ پودر,جوش شیرین,مایه خمیر,خمیر مایه,خمیرمایه,وانیل,پودر زنجبیل,زنجبیل,پول بیبر,پودر فلفل,"
        "پودر کاری,ادویه کاری,نمک و فلفل,نعنا خشک,نعناع خشک,آب جوش,آب سرد,آب گرم,آب ولرم,گل محمدی,تخم گشنیز,پودر گشنیز,سیاه دانه",
}


def _any(words: str) -> re.Pattern:
    names = sorted((fridge._plain(word) for word in words.split(",")), key=len, reverse=True)
    return re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, names))})(?: ?(?:های|ها|ی))?(?!\w)")


# Mediterranean is a way of cooking more than a list of forbidden foods: something typical and vegetables have to be in
# it, and what it hardly uses has to be out.
_TYPICAL = _any("olive oil,olive,fish,salmon,tuna,sardine,cod,barramundi,snapper,trout,mackerel,prawn,shrimp,squid,calamari,octopus,"
                "mussel,seafood,chickpea,lentil,bean,white bean,cannellini,kidney bean,broad bean,hummus,tahini,walnut,almond,pine nut,"
                "روغن زیتون,زیتون,ماهی,سالمون,تن ماهی,قزل آلا,میگو,نخود,عدس,لوبیا,باقالی,ارده,گردو,بادام")
_VEGETABLES = _any("tomato,cucumber,capsicum,bell pepper,eggplant,aubergine,zucchini,courgette,spinach,lettuce,rocket,kale,cabbage,"
                   "cauliflower,broccoli,carrot,celery,leek,artichoke,fennel,mushroom,green bean,pea,asparagus,onion,beetroot,okra,salad,"
                   "گوجه,گوجه فرنگی,خیار,فلفل دلمه,فلفل دلمه ای,بادمجان,کدو,کدو سبز,اسفناج,کاهو,کلم,گل کلم,بروکلی,هویج,کرفس,قارچ,لوبیا سبز,"
                   "نخود فرنگی,پیاز,چغندر,سبزی")
_HARDLY = _any("beef,lamb,mutton,goat,pork,veal,mince,steak,bacon,ham,prosciutto,pancetta,chorizo,salami,pepperoni,sausage,liver,kidney,"
               "tongue,oxtail,shank,brisket,lard,tallow,suet,butter,ghee,cream,heavy cream,thickened cream,whipped cream,sugar,brown sugar,"
               "icing sugar,syrup,condensed milk,ice cream,chocolate,"
               "گوشت,گوسفندی,گوساله,ماهیچه,زبان,جگر,دنبه,سوسیس,کالباس,ژامبون,راسته,فیله,کره,خامه,روغن حیوانی,روغن کرمانشاهی,شکر,پودر قند,شکلات")
_NOT_BUTTER = _any("peanut butter,almond butter,butter bean,butter lettuce,kidney bean,ice cream bean,کره بادام زمینی,فیله مرغ,فیله ماهی,گوشت مرغ,گوشت ماهی")


def _mediterranean(lines: list[str]) -> tuple[bool, bool]:
    """Whether it is, and whether it still could be (nothing in it speaks against it)."""
    text = " | ".join(" ".join(fridge._plain(line.replace("\u200c", " ")).split()) for line in lines)
    beans = "kidney bean" in text or "butter bean" in text
    possible = not _HARDLY.search(_NOT_BUTTER.sub(" ", text))
    return possible and bool(_TYPICAL.search(text) or beans) and bool(_VEGETABLES.search(text)), possible


def _table() -> dict[str, str]:
    table = {}
    for flags, words in _FOODS.items():
        for word in words.split(","):
            table[fridge._plain(word)] = flags
    return table


_TABLE = _table()
_LONGEST = max(len(name.split()) for name in _TABLE)
_NOT_REALLY = re.compile(r"\b(?:vegan|plant[- ]based|vegetarian|meat[- ]free|meatless|mock)\b|گیاهی|وگان")
_GLUTEN_FREE = re.compile(r"\bgluten[- ]?free\b|بدون گلوتن")
_DAIRY_FREE = re.compile(r"\b(?:dairy|lactose)[- ]?free\b")


def what_is(line: str) -> str | None:
    """The flags of the foods in an ingredient line, or None when it names none this file knows."""
    low = line.lower().replace("\u200c", " ")
    # an endnote such as "(or beef)" counts as an ingredient too, so nothing in brackets is dropped
    words = fridge._plain(re.sub(r"[()\[\]]", " ", low)).split()
    found, known, at = set(), False, 0
    while at < len(words):
        for length in range(min(_LONGEST, len(words) - at), 0, -1):
            name = " ".join(words[at:at + length])
            flags = _TABLE.get(name)
            if flags is None and not name.isascii():  # "پیازهای" → "پیاز", "پنیری"
                flags = _TABLE.get(re.sub(r"\s?(?:های|ها|ی)$", "", name))
            if flags is not None:
                found |= set(flags)
                known = True
                at += length
                break
        else:
            at += 1
    if not known:
        return None
    if _NOT_REALLY.search(low):
        found = (found - set("mfde")) | {"p"}
    if _GLUTEN_FREE.search(low):
        found.discard("g")
    if _DAIRY_FREE.search(low):
        found = (found - {"d"}) | {"p"}
    return "".join(sorted(found))


def valid(diets) -> list[str]:
    """Only diets that exist, each once, in the app's order."""
    if isinstance(diets, str):
        try:
            diets = json.loads(diets)
        except ValueError:
            return []
    if not isinstance(diets, (list, tuple)):
        return []
    return [name for name in NAMES if name in diets]


def work_out(ingredients: list[dict], estimate: dict | None, said: list[str] | None, title: str = "",
             category: str = "") -> tuple[list[str], str]:
    """The diets, and what they rest on: "rules", "ai", or "unclear" while an AI could still tell more."""
    lines = [str(item.get("text", "")).strip() for item in ingredients if isinstance(item, dict)]
    lines = [line for line in lines if line]
    if not lines:
        return [], "rules"
    kinds = [what_is(line) for line in lines]
    clear = all(kind is not None for kind in kinds)
    has = set("".join(kind or "" for kind in kinds))
    mediterranean, could_be = _mediterranean(lines)
    allowed = {
        "carnivore": not has & set("pcgh") and bool(has & set("mfe")),
        "keto": "c" not in has,
        "low_carb": "c" not in has,
        "high_protein": False,
        "mediterranean": mediterranean,
        "vegetarian": not has & set("mf"),
        "vegan": not has & set("mfdeh"),
        "gluten_free": "g" not in has,
        "dairy_free": "d" not in has,
    }
    if clear:
        fits = {name for name, ok in allowed.items() if ok}
    else:
        # carbs hide in lines nobody recognised, and carnivore can't be told from one known steak
        fits = {name for name in said or [] if allowed.get(name) or name in ("low_carb", "high_protein")}
        if mediterranean or (could_be and "mediterranean" in (said or [])):
            fits.add("mediterranean")
    each = (estimate or {}).get("per_serving") or {}
    # an estimate that left ingredients out would call a cake low in carbs
    if each and estimate.get("matched") == estimate.get("total"):
        try:
            carbs = float(each["carbs"]) - float(each.get("fiber") or 0)
            protein, calories = float(each["protein"]), float(each.get("kcal") or 0)
        except (KeyError, TypeError, ValueError):
            pass
        else:
            share = carbs * 4 / calories if calories > 0 else 1.0
            starchy = "c" in has or not clear
            for name, ok in (("keto", carbs <= KETO_CARBS and (not starchy or share <= KETO_SHARE)),
                             ("low_carb", carbs <= LOW_CARBS and (not starchy or share <= LOW_SHARE)),
                             ("high_protein", protein >= MUCH_PROTEIN)):
                fits.discard(name)
                if ok:
                    fits.add(name)
    if category in _DOUGH and not has & set("cg") and not _INSTEAD.search(f"{title} {' '.join(lines)}".lower().replace("\u200c", " ")):
        fits -= {"keto", "low_carb", "gluten_free", "carnivore"}
    if "carnivore" in fits or "keto" in fits:
        fits.add("low_carb")
    if "vegan" in fits:
        fits |= {"vegetarian", "dairy_free"}
    return valid(list(fits)), "rules" if clear else ("ai" if said is not None else "unclear")


def _json(text, default):
    try:
        return json.loads(text) if text else default
    except ValueError:
        return default


def refresh(recipe_id: int, forget_ai: bool = False) -> None:
    """Works a recipe's diets out again, after its ingredients or nutrition changed. [forget_ai]: what the AI said was
    about other ingredients."""
    row = db.one("SELECT title, category, ingredients, nutrition_estimate, diets_ai, diets_from FROM recipes WHERE id = ?", (recipe_id,))
    if row is None or row["diets_from"] == "you":
        return
    said = None if forget_ai or row["diets_ai"] is None else valid(row["diets_ai"])
    diets, how = work_out(_json(row["ingredients"], []), _json(row["nutrition_estimate"], None), said,
                          row["title"], row["category"])
    db.execute("UPDATE recipes SET diets = ?, diets_from = ?, diets_ai = ? WHERE id = ? AND diets_from != 'you'",
               (json.dumps(diets), how, None if said is None else json.dumps(said), recipe_id))


def words(diets) -> str:
    return ", ".join(NAMES[name] for name in valid(diets))
