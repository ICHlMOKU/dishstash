"""Which diets a recipe fits: carnivore, keto, low carb, paleo, pescatarian, vegan, gluten free, nut free and others.

Unlike a category there can be several. What decides, in this order:
1. What the person picked, which nothing changes afterwards.
2. The ingredients: every food this file knows says what it is (meat, dairy, gluten, starch…). When every line is known
   that settles it, without an AI. It knows them in English and Persian; a line in another language counts as what it is
   in English: in the recipe's translation, in what the AI called it for the nutrition, or as the AI is asked for it.
3. With lines it doesn't know, the AI's answer, but never against a line it does know: a recipe with chicken isn't
   vegetarian, whatever the AI said.
Carbs and protein come from the nutrition estimate once there is one, as amounts matter: a teaspoon of sugar in a pot
of stew is still keto.
"""

from __future__ import annotations

import json
import re
import unicodedata

from . import db, fridge, language

NAMES = {
    "carnivore": "Carnivore", "keto_carnivore": "Keto carnivore", "keto": "Keto", "low_carb": "Low carb", "low_calorie": "Low calorie",
    "high_protein": "High protein", "paleo": "Paleo", "mediterranean": "Mediterranean", "pescatarian": "Pescatarian",
    "vegetarian": "Vegetarian", "vegan": "Vegan", "gluten_free": "Gluten free", "dairy_free": "Dairy free", "egg_free": "Egg free",
    "nut_free": "Nut free", "no_pork_alcohol": "No pork or alcohol",
}

KETO_CARBS = 10  # grams per serving, without the fiber
LOW_CARBS = 25
MUCH_PROTEIN = 30
FEW_CALORIES = 400  # a serving of a meal
# A slice of bread, a spoon of sauce or a biscuit has few calories because it's small, so for these the number says nothing.
_NO_MEAL = {"bread", "sauce", "dessert", "drink", "pickle", "snack"}
# With flour, sugar or rice in it, few grams can just mean a small piece (one garlic bread ball has 10 g), so there the
# carbs may also only be this share of the calories.
KETO_SHARE = 0.10
# Without any of those, this small a share is keto however big a serving is: a whole kebab counted as one serving.
TINY_SHARE = 0.05
LOW_SHARE = 0.26

# These are made of dough, pasta or rice. With none among the ingredients the recipe came in without it (seen 27 Dec: a
# garlic bread with only its topping would be keto and gluten free), so nothing is said about carbs or gluten.
_DOUGH = {"bread", "pizza", "pasta", "rice"}
_INSTEAD = re.compile(r"almond (?:flour|meal)|coconut flour|psyllium|cauliflower|zucchini|courgette|shirataki|konjac|"
                      r"(?:آرد|پودر) (?:بادام|نارگیل)|پسیلیوم|گل کلم|کدو|\bketo\b|کتو|low[- ]carb|gluten[- ]?free")

GUIDE = f"""carnivore: only animal foods (meat, fish, eggs, butter, cheese) and salt or dry spices; no plants at all
keto_carnivore: animal foods, with only a little onion, garlic, herbs, lemon, oil or spice for taste; no other plants
keto: about {KETO_CARBS} g of carbs or less per serving; no flour, sugar, rice, pasta, potato, bread or beans
low_carb: about {LOW_CARBS} g of carbs or less per serving
low_calorie: {FEW_CALORIES} kcal or less per serving of a whole meal
high_protein: {MUCH_PROTEIN} g of protein or more per serving
paleo: meat, fish, eggs, vegetables, fruit, nuts; no grains, beans, dairy, potatoes, sugar or seed oils
mediterranean: vegetables with olive oil, fish, beans or nuts; chicken, eggs, yoghurt, cheese, bread and rice are fine; no \
red or processed meat, butter, cream or added sugar
pescatarian: no meat or poultry, nor stock made from them; fish, eggs and dairy are fine
vegetarian: no meat, poultry, fish, or stock made from them
vegan: vegetarian, and no dairy, eggs or honey
gluten_free: no wheat, barley or rye, nor soy sauce, breadcrumbs or other foods made with them
dairy_free: no milk, butter, cheese, yoghurt or cream
egg_free: no eggs, nor foods made with them such as mayonnaise
nut_free: no nuts or peanuts, nor foods made with them such as pesto or marzipan
no_pork_alcohol: no pork, bacon, ham or lard, and no wine, beer, spirits or mirin"""

FIELD = {"type": "array", "items": {"type": "string", "enum": list(NAMES)}}
RULE = ("- diets: every diet ALL the ingredients fit, or an empty list. Leave a diet out when you aren't sure. From:\n"
        + "\n".join(f"  {line}" for line in GUIDE.splitlines()))

# What foods are. m meat, f fish, d dairy, e egg, h honey, g gluten, c starch or sugar, p any other plant food.
# Salt, water and dry spices are nothing in particular: they fit every diet.
_FOODS = {
    "m": "chicken,beef,lamb,mutton,goat,pork,veal,turkey,duck,meat,steak,mince,bacon,ham,prosciutto,pancetta,chorizo,salami,"
         "pepperoni,liver,kidney,tongue,oxtail,shank,brisket,tallow,lard,suet,duck fat,bone broth,chicken stock,beef stock,"
         "chicken broth,beef broth,chicken bouillon,gelatin,gelatine,bone marrow,quail,rabbit,venison,kangaroo,"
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
         "apple vinegar,apple cider vinegar,mustard,dijon mustard,dijon,vegetable stock,vegetable broth,wine,red wine,white wine,harissa,sriracha,"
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

# What real recipes say besides, found by running 88,000 ingredient lines of five big recipe sites through this table. The
# longest name wins, so these also put right what one word alone gets wrong: a beef tomato isn't beef, oyster mushrooms
# aren't oysters, corn oil has no starch and goat's cheese isn't goat.
_MORE = [
    ("m", "goose,pheasant,squab,pigeon,poussin,hen,cornish hen,game hen,cornish game hen,gammon,pastrami,corned beef,filet mignon,sirloin,chuck,"
          "ground chuck,ground round,tenderloin,ribeye,rib eye,pork rib,beef rib,short rib,spare rib,sparerib,prime rib,lamb rib,back rib,baby back rib,"
          "rib roast,mortadella,speck,guanciale,nduja,bresaola,foie gras,sweetbread,tripe,trotter,ham hock,hock,bison,elk,buffalo meat,dripping,"
          "beef dripping,demi glace,pork rind,crackling,jerky,snail,stock,broth,stock cube,bouillon,bouillon cube,corn fed chicken,beef bone,marrow bone,"
          "chicken bone,soup bone,veal bone,pork bone,ham bone,lamb bone,pate,bouillon granule,veal scallop,liverwurst,capicola,soppressata"),
    ("mg", "black pudding,haggis,hot dog,frankfurter,bratwurst,kielbasa,andouille,merguez,morcilla,spam"),
    ("f", "halibut,tilapia,catfish,haddock,sea bass,bass,monkfish,sole,flounder,plaice,skate,turbot,whiting,pollock,hake,mullet,red mullet,swordfish,"
          "mahi mahi,branzino,grouper,perch,bream,eel,crabmeat,crab meat,lobster meat,crawfish,crayfish,langoustine,cockle,whelk,abalone,cuttlefish,"
          "bonito,bonito flake,katsuobushi,dashi,nam pla,nuoc mam,anchovy paste,clam juice,tuna steak,salmon steak,halibut steak,fish steak,swordfish steak,"
          "cod steak,fish bone,shrimp stock,seafood,seafood stock,butter clam,clam broth,lobster stock,tobiko,arctic char,sturgeon,sprat,lox"),
    ("d", "half and half,queso fresco,queso,gorgonzola,stilton,roquefort,chevre,goat cheese,goat s cheese,goat milk,goat s milk,goat yogurt,goat s yogurt,"
          "goat s milk cheese,goat feta,sheep milk,boursin,provolone,monterey jack,pepper jack,gouda,havarti,manchego,asiago,cotija,fontina,emmental,burrata,"
          "clotted cream,camembert,taleggio,muenster,edam,jarlsberg,stracchino,crema,mexican crema,curd cheese"),
    ("dc", "whipped topping,cool whip,irish cream,creme chantilly,sherbet,frozen yogurt,frozen yoghurt,white chocolate,chocolate milk,butterscotch,toffee,"
           "cream liqueur"),
    ("dce", "eggnog,creme anglaise"), ("dcp", "nutella,hazelnut spread,chocolate hazelnut spread"), ("de", "ranch dressing,ranch,caesar dressing,hollandaise,bearnaise"),
    ("dp", "tzatziki,pesto"), ("dgc", "cream of mushroom soup,cream of chicken soup,cream of celery soup,croissant,cream cracker"),
    ("dgce", "brioche,tortellini,ravioli,panettone"),
    ("e", "quail egg,duck egg,goose egg,quail s egg,egg wash,egg substitute,tartar sauce,tartare sauce,remoulade,miracle whip"),
    ("gc", "pizza dough,bread dough,pie dough,tart dough,dough,pie crust,pie shell,tart shell,tart crust,pastry shell,ciabatta,sourdough,sourdough starter,focaccia,"
           "bread roll,dinner roll,hoagie roll,kaiser roll,crusty roll,sandwich roll,bagel,muffin,english muffin,toast,crostini,matzo,matzoh,matzo meal,"
           "matzoh meal,pretzel,waffle,pancake,cornbread,gingersnap,wafer,vanilla wafer,oreo,shortbread,brownie,brownie mix,flatbread,chapati,roti,"
           "orzo,tagliatelle,pappardelle,orecchiette,ziti,rigatoni,farfalle,fusilli,cavatappi,bucatini,vermicelli,angel hair,cannelloni,manicotti,"
           "gnocchi,spaghettini,fettucini,linguini,capellini,ditalini,rotini,farro,spelt,freekeh,kamut,wheat germ,wheat bran,bran,wheat berry,soba,"
           "wonton wrapper,gyoza wrapper,dumpling wrapper,spring roll wrapper,egg roll wrapper,cornflake,corn flake,granola,cream of wheat,cookie butter,"
           "rice krispy,stuffing,stuffing mix,tempura,batter,soba noodle,cake mix,kecap manis,sweet soy sauce,black bean sauce,gochujang,pumpernickel"),
    ("g", "shoyu,ponzu,soybean paste"), ("gp", "malt vinegar"),
    ("cm", "marshmallow,mini marshmallow"),
    ("c", "butternut squash,butternut,acorn squash,winter squash,kabocha,delicata squash,yam,watermelon,lychee,persimmon,currant,dried currant,prune,"
          "dried cranberry,dried cherry,dried blueberry,dried pear,dried apple,dried peach,dried mango,candied fruit,candied ginger,candied orange peel,"
          "candied lemon peel,candied citron,candied cherry,candied peel,crystallised ginger,crystallized ginger,mixed peel,glace cherry,maraschino cherry,"
          "chutney,mango chutney,cranberry sauce,relish,pickle relish,preserve,jelly,marmalade,cordial,lemon curd,mincemeat,applesauce,apple sauce,"
          "apple butter,pie filling,cherry pie filling,popcorn,tortilla chip,potato chip,corn chip,masa,masa harina,hominy,grit,arrowroot,glucose,treacle,"
          "black treacle,millet,buckwheat,buckwheat flour,sorghum,sorghum flour,teff,amaranth,tapioca flour,tapioca starch,potato flour,chickpea flour,"
          "gram flour,besan,corn flour,cassava flour,sweet rice flour,glutinous rice flour,rice paper,rice paper wrapper,rice cake,rice stick,"
          "rice vermicelli,sweetcorn,cream style corn,creamed corn,custard powder,pudding mix,sprinkle,frosting,icing,candy,sweet tart,fondant,mirin,"
          "grenadine,lemonade,tonic water,ginger ale,ginger beer,root beer,cream soda,cream of coconut,sorbet,gelato,butterscotch chip,plum sauce,"
          "duck sauce,cocktail sauce,liqueur,orange liqueur,coffee liqueur,triple sec,cointreau,grand marnier,kahlua,amaretto,limoncello,creme de cassi,"
          "creme de menthe,chartreuse,frangelico,cider,apple cider,hard cider,black eyed pea,pigeon pea,dried pea,yellow pea,carob,chestnut,"
          "chestnut puree,stem ginger,honeycomb,muscovado,demerara,turbinado,jaggery,piloncillo,panela,rock sugar,nectar,mandarin segment,"
          "barbeque sauce,sweet relish,peppermint candy,gummy,instant polenta,potato flake,hash brown,tater tot,french fry"),
    ("p", "beet,beet green,arugula,radish,brussel sprout,sprout,radicchio,endive,belgian endive,escarole,frisee,squash,yellow squash,summer squash,spaghetti squash,"
          "pattypan squash,bok choy,pak choi,bok choi,choy sum,gai lan,chinese broccoli,chard,swiss chard,collard,collard green,mustard green,turnip green,"
          "dandelion green,spring green,mixed green,salad green,baby green,cavolo nero,kohlrabi,daikon,tomatillo,celeriac,celery root,jicama,horseradish,"
          "wasabi,wasabi powder,wasabi paste,galangal,gingerroot,serrano,chile,poblano,habanero,chipotle,guajillo,ancho,anaheim chile,scotch bonnet,"
          "pimento,pimiento,pepperoncini,cornichon,samphire,kombu,wakame,truffle,morel,chanterelle,porcini,shiitake,enoki,cremini,portobello,portobella,"
          "maitake,oyster mushroom,king oyster mushroom,lobster mushroom,hen of the wood,chicory,sorrel,mizuna,mesclun,mache,romaine,iceberg,bibb lettuce,"
          "little gem,lovage,shiso,perilla,pandan leaf,borage,nettle,purslane,rutabaga,swede,chayote,bamboo shoot,water chestnut,heart of palm,palm heart,"
          "nopale,fiddlehead,cardoon,salsify,sunchoke,jerusalem artichoke,ramp,chervil,salsa,salsa verde,pico de gallo,guacamole,chimichurri,adobo,adobo sauce,"
          "chipotle in adobo,curry paste,red curry paste,green curry paste,sambal,sambal oelek,chilli paste,chili paste,chile paste,vinaigrette,italian dressing,"
          "salad dressing,shortening,vegetable shortening,crisco,corn oil,grape seed oil,grapeseed oil,rice bran oil,avocado oil,walnut oil,almond oil,"
          "pumpkin seed oil,cooking oil,frying oil,rice wine vinegar,rice wine,wine vinegar,champagne vinegar,sherry vinegar,cider vinegar,malt free vinegar,"
          "sugar snap pea,sugar snap,snap pea,snow pea,mangetout,mange tout,string bean,runner bean,french bean,wax bean,haricot vert,snake bean,bean curd,"
          "beansprout,mung bean sprout,soybean,soya bean,baby corn,baby sweetcorn,grape tomato,cherry tomato,plum tomato,beef tomato,beefsteak tomato,"
          "lamb s lettuce,lamb lettuce,banana shallot,banana pepper,crab apple,celery rib,celery stick,celery heart,walnut meat,nut meat,coconut meat,"
          "unsweetened chocolate,baking chocolate,unsweetened baking chocolate,coconut butter,nut butter,cashew butter,cocoa nib,cacao nib,cacao,cacao powder,"
          "nut,mixed nut,pepita,hemp seed,flax,flax seed,flaxseed meal,flax meal,flax seed meal,hazelnut flour,cashew flour,pumpkin seed kernel,"
          "pasta sauce,spaghetti sauce,pizza sauce,marinara,marinara sauce,tomato sauce,sun dried tomato,"
          "green pepper,yellow pepper,orange pepper,red pepper,sweet pepper,sweet red pepper,roasted red pepper,roasted pepper,green bell pepper,"
          "red bell pepper,piquillo pepper,poblano pepper,habanero pepper,serrano pepper,jalapeno pepper,shishito pepper,padron pepper,chile pepper,chili pepper,"
          "green chile,green chilli,green chili,red chile,red chilli,red chili,bird s eye chilli,thai chile,thai chilli,"
          "cranberry,rhubarb,plum,apricot,nectarine,kiwi,kiwi fruit,papaya,pomegranate,pomegranate seed,passion fruit,quince,kumquat,clementine,tangerine,"
          "mandarin,mandarin orange,grapefruit,melon,cantaloupe,honeydew,honeydew melon,guava,dragon fruit,star fruit,blackberry,gooseberry,redcurrant,"
          "blackcurrant,boysenberry,mulberry,fruit,lime zest,lemon peel,orange peel,lemongra,preserved lemon,"
          "brandy,cognac,vodka,rum,bourbon,whisky,whiskey,gin,tequila,mezcal,sherry,port,madeira,marsala,vermouth,champagne,prosecco,sake,calvado,kirsch,"
          "armagnac,grappa,pernod,ouzo,absinthe,campari,bitter,angostura bitter,aperol,sofrito,tapenade,nutritional yeast,veggie"),
    ("", "vanilla bean,vanilla pod,vanilla bean paste,vanilla paste,coffee bean,coffee,instant coffee,espresso,espresso powder,coffee granule,tea,black tea,green tea,"
         "tea bag,matcha,club soda,soda water,sparkling water,mineral water,seltzer,cake yeast,fleur de sel,mace,marjoram,sage,savory,summer savory,"
         "caraway,caraway seed,poppy seed,nigella seed,anise seed,aniseed,anise,fennel seed,celery seed,celery salt,garlic salt,onion salt,mustard seed,curry leaf,"
         "kaffir lime leaf,makrut lime leaf,lime leaf,bouquet garni,herbe de provence,five spice,five spice powder,chaat masala,file powder,juniper berry,juniper,"
         "pumpkin pie spice,pumpkin spice,apple pie spice,chile powder,red chile powder,chipotle powder,chipotle chile powder,chipotle chili powder,"
         "ancho chile powder,ancho chili powder,chile flake,red chile flake,red chili flake,red chilli flake,crushed red pepper,ground red pepper,hot pepper flake,"
         "red pepper powder,hot red pepper,cooking spray,nonstick cooking spray,nonstick spray,pan spray,"
         "splenda,sweetener,monk fruit,peppermint extract,almond extract,orange extract,lemon extract,coffee extract,coffee essence,rum extract,"
         "asafoetida,hing,annatto,dill seed,fenugreek seed,meat tenderizer,pasta water,pasta cooking water,potato water,aleppo pepper,szechuan pepper,"
         "sichuan peppercorn,lemon pepper,dried chive,dried herb,dried rosemary,dried tarragon,dried sage,dried marjoram,powdered ginger,onion flake,"
         "monosodium glutamate,lavender,rose petal,berbere,gochugaru,togarashi,achiote,smoked salt,maple extract,lecithin,food dye,food color,gelatin free,parchment paper,cupcake liner,pectin,citric acid,baking spray"),
    ("m", "serrano ham,honeycomb tripe,rump roast,chuck roast,pot roast,roast beef,loin chop,rib chop,duckling,suckling pig,pig cheek,pig,capon,guinea fowl,ostrich,bologna,fatback,"
          "schmaltz,scrapple,bacon bit"),
    ("mg", "gravy,gravy mix"),
    ("f", "fish broth,shrimp broth,lobster broth,seafood broth,dashi stock,lemon sole,shad,scrod,codfish,bluefish,kipper,smelt,whitebait,pompano,mako shark,cusk,fish ball"),
    ("d", "velveeta,bocconcini,fromage blanc,bechamel,alfredo sauce"), ("ce", "meringue,macaroon,amaretti"),
    ("p", "vegetable bouillon,vegetable stock cube,vegetable bouillon cube,mushroom broth,mushroom stock,tomato broth,chestnut mushroom,bread and butter pickle,pinenut,"
          "soy yogurt,soy yoghurt,almond yogurt,almond yoghurt,oat yogurt,soy cream,oat cream,cashew cream,cashew milk,taco sauce,enchilada sauce,picante sauce,romesco,"
          "cabernet,cabernet sauvignon,merlot,chardonnay,riesling,pinot noir,pinot grigio,chianti,sauvignon blanc,zinfandel,burgundy,cachaca,pisco,scotch,"
          "broccolini,broccoli rabe,rabe,cress,micro green,satsuma,yuzu,citron,dressing,lotus root,lotu root,edible flower,umeboshi"),
    ("gp", "ale,pale ale,lager"),
    ("gc", "wonton skin,biscotti,challah,crepe,doughnut,donut,streusel,pierogi,pierogy,pizza crust,crust,roll,hamburger roll,hot dog roll,hot dog bun,crescent roll,baking mix,"
           "bisquick,cereal,chex,farina,saltine,ginger snap,sponge finger,crumpet,scone"),
    ("c", "rice milk,taco shell,tostada,tostada shell,marzipan,praline,halva,halvah,licorice,liquorice,fudge,yuca,yucca,taro,taro root,sago,coke,sweet and sour sauce,"
          "sour mix,jellybean,jelly bean,hot chocolate mix,hot chocolate powder,hot cocoa mix,frozen limeade concentrate,date syrup,hibiscus syrup,caramel sauce"),
]


# what taking the plural off leaves behind: "peaches" → "peache", "bay leaves" → "bay leave", "chillies" → "chilly"
_SINGULAR = {"peache": "peach", "radishe": "radish", "squashe": "squash", "leave": "leaf", "chilly": "chilli", "chily": "chili", "cooky": "cookie", "halve": "half",
             "loave": "loaf", "pretzle": "pretzel", "garlicky": "garlic", "chily": "chili"}


def _name(text: str) -> str:
    return " ".join(_SINGULAR.get(word, word) for word in fridge._plain(text).split())


def _any(words: str) -> re.Pattern:
    names = sorted((_name(word) for word in words.split(",")), key=len, reverse=True)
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



def _text(lines: list[str]) -> str:
    return " | ".join(" ".join(_name(re.sub(r"[()\[\]]", " ", line.lower().translate(_ACCENTS).replace("\u200c", " "))).split()) for line in lines)


# "without nuts", "egg free": what comes after or before isn't in it
_WITHOUT = re.compile(r"\b(?:no|without) (?:any )?\w+|\b(?:nut|peanut|egg|alcohol) (?:and \w+ )?free\b|\beggless\b|بدون (?:تخم مرغ|\w+)")

_NUTS = _any("nut,mixed nut,almond,walnut,pistachio,cashew,peanut,hazelnut,pine nut,pecan,macadamia,brazil nut,chestnut,nutella,pesto,praline,"
             "marzipan,nougat,frangipane,amaretti,macaron,dukkah,satay,gianduja,granola,muesli,baklava,fesenjan,fesenjoon,pad thai,"
             "vegan cheese,vegan cream,vegan cream cheese,vegan butter,vegan yoghurt,vegan milk,"
             "بادام,گردو,پسته,فندق,بادام زمینی,بادوم,آجیل,نوتلا,پستو,فسنجان,فسنجون,باقلوا,سوهان,گز,قطاب")
_NOT_NUTS = _any("water chestnut")
# foods that usually have egg in them without saying so, and dishes that are made of it
_EGGS = _any("egg,mayonnaise,mayo,aioli,cake,cookie,ladyfinger,nugget,meatball,brioche,meringue,custard,ice cream,hollandaise,bearnaise,"
             "tartare sauce,ranch dressing,caesar dressing,crab stick,omelette,omelet,frittata,quiche,carbonara,shakshuka,pavlova,"
             "french toast,kuku,تخم مرغ,مایونز,کیک,بستنی,ناگت,کوکو,املت,نیمرو,خاگینه,شکشوکه,میرزا قاسمی,نرگسی")
_NOT_EGGS = _any("flax egg,chia egg,egg replacer,vegan mayonnaise,vegan mayo,rice cake,fish cake")

_PORK_ALCOHOL = _any("pork,bacon,ham,prosciutto,pancetta,guanciale,chorizo,salami,pepperoni,mortadella,nduja,speck,lard,sausage,bratwurst,"
                     "frankfurter,hot dog,gelatin,gelatine,marshmallow,"
                     "wine,beer,stout,lager,ale,hard cider,vodka,rum,brandy,cognac,whisky,whiskey,bourbon,gin,tequila,sake,mirin,shaoxing,"
                     "marsala,sherry,port wine,vermouth,liqueur,kahlua,bailey,amaretto,cointreau,triple sec,grand marnier,limoncello,"
                     "kirsch,champagne,prosecco,خوک,بیکن,شراب,آبجو,ودکا,ویسکی")
_NOT_PORK_ALCOHOL = _any("turkey bacon,beef bacon,lamb bacon,chicken sausage,beef sausage,lamb sausage,turkey sausage,turkey ham,chicken ham,"
                         "beef salami,turkey salami,beef pepperoni,turkey pepperoni,beef gelatin,beef gelatine,fish gelatin,halal gelatin,"
                         "halal gelatine,halal sausage,halal bacon,vegan sausage,vegetarian sausage,vegan bacon,vegan marshmallow,"
                         "halal marshmallow,wine vinegar,rice wine vinegar,champagne vinegar,sherry vinegar,ginger beer,root beer,ginger ale,"
                         "non alcoholic beer,non alcoholic wine,سرکه شراب,سرکه شراب قرمز,بیکن گوساله,بیکن بوقلمون,بیکن گوشت")

# besides dairy and gluten: other grains, beans, white potatoes, sugar and seed oils
_NOT_PALEO = _any("sugar,rice,potato,corn,cornstarch,cornflour,starch,bean,lentil,chickpea,split pea,pea,quinoa,golden syrup,corn syrup,syrup,jam,"
                  "polenta,cornmeal,ketchup,barbecue sauce,bbq sauce,sweet chilli sauce,sweet chili sauce,soda,cola,chocolate,caramel,hummus,"
                  "edamame,peanut,tofu,tempeh,soy,tamari,miso,margarine,canola oil,vegetable oil,sunflower oil,soybean oil,basmati,"
                  "arborio,شکر,قند,پودر قند,برنج,سیب زمینی,ذرت,نشاسته,لوبیا,عدس,نخود,نخودچی,لپه,ماش,باقالی,باقلا,نخود فرنگی,کچاپ,شکلات,"
                  "نبات,شربت,بادام زمینی,مربا,سویا")
_PALEO = _any("sweet potato,green bean,vanilla bean,coffee bean,cocoa bean,cauliflower rice,maple syrup,date syrup,coconut sugar,sugar snap pea,"
              "sugar free,سیب زمینی شیرین,لوبیا سبز")


def _none_of(bad: re.Pattern, fine: re.Pattern, text: str) -> bool:
    return not bad.search(fine.sub(" ", _WITHOUT.sub(" ", text)))


# What may season a keto carnivore dish. "A little" is up to three onions, a cup of herbs or half a cup of oil.
_SEASONING = _any("onion,red onion,brown onion,shallot,spring onion,scallion,chive,garlic,ginger,ginger root,chilli,chili,chile,jalapeno,jalapeno pepper,serrano,serrano pepper,serrano chile,habanero,thai chile,green chilli,red chilli,green chili,"
                  "red chili,bird s eye chilli,chipotle,gingerroot,horseradish,wasabi,caper,lemon,lime,lemon peel,lime zest,"
                  "lemon juice,lime juice,lemon zest,parsley,coriander,cilantro,basil,mint,dill,thyme,rosemary,tarragon,herb,fresh herb,"
                  "oil,olive oil,vegetable oil,sesame oil,coconut oil,avocado oil,canola oil,vinegar,white vinegar,apple cider vinegar,mustard,"
                  "dijon,dijon mustard,hot sauce,tomato paste,"
                  "پیاز,پیازچه,موسیر,سیر,زنجبیل تازه,لیمو,لیمو ترش,لیموترش,آبلیمو,آب لیمو,جعفری,گشنیز,ریحان,نعنا,نعناع,شوید,مرزه,ترخون,"
                  "روغن,روغن زیتون,روغن مایع,روغن کنجد,روغن نارگیل,سرکه,خردل,سس خردل,رب,رب گوجه,رب گوجه فرنگی,فلفل تند,فلفل سبز")
_COUNTED = _any("onion,red onion,brown onion,پیاز")
_NUMBER = re.compile(r"(\d+(?:[.,]\d+)?)?\s*([½¼¾⅓⅔])?(?:\s*/\s*(\d+))?")
_PARTS = {"½": .5, "¼": .25, "¾": .75, "⅓": .33, "⅔": .67}


def _is_little(line: str, english: str = "") -> bool:
    low = line.lower().replace("\u200c", " ").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).strip()
    found = _NUMBER.match(low)
    whole, part, under = found.groups()
    if not whole and not part:
        return True
    much = float((whole or "0").replace(",", ".")) / (float(under) or 1 if under else 1) + _PARTS.get(part, 0)
    rest, plain = low[found.end():].strip(), fridge._plain(f"{line} {english}")
    if re.match(r"(?:kg|kilo|کیلو)", rest):
        much, rest = much * 1000, "g"
    if re.match(r"(?:g|gr|gram|grams|ml|گرم)\b", rest):
        return much <= 250
    if re.match(r"(?:cup|پیمانه|لیوان)", rest):
        return much <= (.5 if _any("oil,روغن").search(plain) else 1)
    return much <= 3 or not _COUNTED.search(plain)


_SPOONS = re.compile(r"(tea ?spoons?|tsps?|t|table ?spoons?|tbsps?|tbs|tbl|pinch(?:es)?|dash(?:es)?|drops?|قاشق چای ?خوری|قاشق غذا ?خوری|ق چ|ق غ|پنس)\b", re.I)


def _teaspoons(line: str) -> float:
    """How many teaspoons a line is, or a lot when it says anything else: a spoon of sugar in a stew is next to nothing."""
    low = line.lower().replace("\u200c", " ").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).strip()
    found = _NUMBER.match(low)
    whole, part, under = found.groups()
    much = float((whole or "0").replace(",", ".")) / (float(under) or 1 if under else 1) + _PARTS.get(part, 0) or 1.0
    unit = _SPOONS.match(re.sub(r"^(?:an? |level |heaped |small )+", "", low[found.end():].strip()))
    if unit is None:
        return 1000.0
    word = unit.group(1).replace(" ", "")
    if word.startswith(("pinch", "dash", "drop", "پنس")):
        return .2
    return much * (3 if word.startswith(("tab", "tb", "قاشقغذا", "قغ")) else 1)


def _only_seasoned(lines: list[str], kinds: list[str | None], english: list[str]) -> bool:
    """Every plant food in it is there for the taste, and there's only a little of it."""
    for line, kind, meant in zip(lines, kinds, english):
        others = [what_is(_SEASONING.sub(" ", _text([said]))) or "" for said in (line, meant)]
        if "p" in (kind or "") and not (_is_little(line, meant) and "p" not in "".join(others)):
            return False
    return True


def _table() -> dict[str, str]:
    table = {}
    for flags, words in (*_FOODS.items(), *_MORE):
        for word in words.split(","):
            table[_name(word)] = flags
    return table


_TABLE = _table()
_LONGEST = max(len(name.split()) for name in _TABLE)
_NOT_REALLY = re.compile(r"\b(?:vegan|plant[- ]based|vegetarian|meat[- ]free|meatless|mock|imitation)\b(?!(?: [\w-]+)? (?:alternative|substitute|option|equivalent))|گیاهی|وگان")
_GLUTEN_FREE = re.compile(r"\bgluten[- ]?free\b|بدون گلوتن")
_DAIRY_FREE = re.compile(r"\bdairy[- ]?free\b")  # lactose-free milk is still milk
_EGG_FREE = re.compile(r"\b(?:flax|chia) eggs?\b|\begg[- ]?(?:replacer|free)\b|\beggless\b|بدون تخم ?مرغ")


_CHOICE = re.compile(r"[()\[\]]|\s+or\s+|(?<!\d)/|/(?!\d)|\s+یا\s+")


# "jalapeño", "crème fraîche", "purée": without their accents, as the table has them. Arabic letters stay as they are.
_ACCENTS = {code: unicodedata.normalize("NFKD", chr(code))[0] for code in range(0xC0, 0x250) if unicodedata.normalize("NFKD", chr(code))[0].isascii()}
# "juice of half a lemon", "tomatoes with their juice": next to no sugar, unlike a glass of orange juice
_SOUR = re.compile(r"\b(?:lemon|lime|yuzu|tomato(?:es)?|cucumber|onion|ginger|garlic|pickle|caper|olive|celery|sauerkraut|kimchi|meat|chicken|beef|lamb|pork|pan|clam|oyster)s?\b")
_SWEET_JUICE = re.compile(r"\b(?:orange|apple|pineapple|grape(?:fruit)?|mango|pomegranate|cranberry|cherry|pear|peach|carrot|clementine|mandarin|tangerine|fruit)s? juice|"
                          r"juices? (?:of|from) .*\b(?:orange|clementine|mandarin|tangerine|grapefruit|apple)")
# said of something else, or of what isn't in it
_ASIDE = re.compile(r"\b(?:sugar[- ]free|no[- ](?:added[- ])?sugar(?:[- ]added)?|without (?:added )?sugar)\b|\bpin[- ]?bones?\b|\bbone[- ]in\b|\bcorn[- ]fed\b|\bsingle malt\b|"
                    r"\([^)]*\b(?:depending|if using|omit|should be)\b[^)]*\)|\bfor (?:dusting|dredging|coating|rubbing|greasing) .*")


def what_is(line: str) -> str | None:
    """The flags of the foods in an ingredient line, or None when it names none this file knows. "Dairy-free" and the
    like count for the food they are said of: in "cow's milk (or dairy-free milk)" the first is still milk."""
    parts: list[str] = []
    line = line.lower().translate(_ACCENTS).replace("\u200c", " ")
    if _SOUR.search(line) and not _SWEET_JUICE.search(line):
        line = re.sub(r"\bjuices?\b", " ", line)
    line = _ASIDE.sub(" ", line)
    if "tomato" in line:
        line = re.sub(r"\bgrapes?\b", " ", line)  # "cherry or grape tomatoes"
    if re.search(r"\boil\b", line) and not re.search(r"\b(?:kernels?|cobs?|ears?)\b", line):
        line = re.sub(r"\b(?:corn|grapes?|rice bran)\b", " ", line)  # "corn, peanut or vegetable oil"
    if "vinegar" in line:
        line = re.sub(r"\b(?:cider|wine|champagne|rice)\b(?! or malt)", " ", line)  # "cider or red wine vinegar"
    if "bean" in line:
        line = re.sub(r"\bkidney\b", " ", line)  # "white kidney or cannellini beans"
    for part in _CHOICE.split(line):
        if parts and (_foods_in(part) is None or _foods_in(parts[-1]) is None):
            parts[-1] += f" {part}"  # "flour (gluten-free)": said of the food before it
        else:
            parts.append(part)
    found = [flags for flags in map(_part_is, parts) if flags is not None]
    return "".join(sorted(set("".join(found)))) if found else None


def _foods_in(low: str) -> set[str] | None:
    # an endnote such as "(or beef)" counts as an ingredient too, so nothing in brackets is dropped
    words = _name(low).split()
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
    return found if known else None


def _part_is(low: str) -> str | None:
    found = _foods_in(low)
    if found is None:
        return None
    if _NOT_REALLY.search(low):
        found = (found - set("mfde")) | {"p"}
    if _GLUTEN_FREE.search(low):
        found.discard("g")
    if _DAIRY_FREE.search(low):
        found = (found - {"d"}) | {"p"}
    if _EGG_FREE.search(low):
        found = (found - {"e"}) | {"p"}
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


def _counted_all(estimate: dict) -> bool:
    if estimate.get("matched") == estimate.get("total"):
        return True
    items = [item for item in estimate.get("items") or [] if isinstance(item, dict)]
    if not items:
        return False
    grams = [float(item["grams"]) if isinstance(item.get("grams"), (int, float)) else 0.0 for item in items]

    def fine(item: dict, weight: float) -> bool:
        if item.get("food"):
            return True
        kind = what_is(str(item.get("text") or ""))
        # a chilli or some parsley that wasn't found changes nothing; flour or sugar would
        return kind == "" or (kind is not None and not set(kind) & set("cgh") and 0 < weight <= sum(grams) * .03)

    return all(fine(item, weight) for item, weight in zip(items, grams))


def _kind(line: str, english: str) -> str | None:
    """What a line is, by its own words and by its English ones: "rote Paprika" sounds like the spice and is a pepper."""
    found = [kind for kind in (what_is(line), what_is(english) if english else None) if kind is not None]
    return "".join(sorted(set("".join(found)))) if found else None


def work_out(ingredients: list[dict], estimate: dict | None, said: list[str] | None, title: str = "",
             category: str = "", english: dict[str, str] | None = None) -> tuple[list[str], str]:
    """The diets, and what they rest on: "rules", "ai", or "unclear" while an AI could still tell more. [english]: what
    ingredient lines in another language say in English."""
    lines = [str(item.get("text", "")).strip() for item in ingredients if isinstance(item, dict)]
    lines = [line for line in lines if line]
    if not lines:
        return [], "rules"
    meant = [(english or {}).get(line, "") for line in lines]
    kinds = [_kind(line, other) for line, other in zip(lines, meant)]
    in_english = [other or line for line, other in zip(lines, meant)]
    both = lines + [other for other in meant if other]
    clear = all(kind is not None for kind in kinds)
    has = set("".join(kind or "" for kind in kinds))
    starch = [_teaspoons(line) for line, kind in zip(lines, kinds) if "c" in (kind or "")]
    mediterranean, could_be = _mediterranean(in_english)
    everything = _text([title, *both])
    allowed = {
        "carnivore": not has & set("pcgh") and bool(has & set("mfe")),
        "keto_carnivore": not has & set("cgh") and bool(has & set("mfe")) and category not in _NO_MEAL and _only_seasoned(lines, kinds, meant),
        "keto": sum(starch) <= 2,
        "low_carb": sum(starch) <= 6 and (bool(has & set("mfe")) or not starch),
        "low_calorie": False,
        "high_protein": False,
        "paleo": not has & set("dg") and _none_of(_NOT_PALEO, _PALEO, _text(both)),
        "mediterranean": mediterranean,
        "pescatarian": "m" not in has,
        "vegetarian": not has & set("mf"),
        "vegan": not has & set("mfdeh"),
        "gluten_free": "g" not in has,
        "dairy_free": "d" not in has,
        "egg_free": "e" not in has and _none_of(_EGGS, _NOT_EGGS, everything),
        "nut_free": _none_of(_NUTS, _NOT_NUTS, everything),
        "no_pork_alcohol": _none_of(_PORK_ALCOHOL, _NOT_PORK_ALCOHOL, everything),
    }
    if clear:
        fits = {name for name, ok in allowed.items() if ok}
    else:
        # carbs hide in lines nobody recognised, and carnivore can't be told from one known steak
        fits = {name for name in said or [] if allowed.get(name) or name in ("low_carb", "high_protein")}
        if mediterranean or (could_be and "mediterranean" in (said or [])):
            fits.add("mediterranean")
    each = (estimate or {}).get("per_serving") or {}
    # an estimate that left ingredients out would call a cake low in carbs (water and salt have nothing to leave out)
    if each and _counted_all(estimate):
        try:
            carbs = float(each["carbs"]) - float(each.get("fiber") or 0)
            protein, calories = float(each["protein"]), float(each.get("kcal") or 0)
        except (KeyError, TypeError, ValueError):
            pass
        else:
            share = carbs * 4 / calories if calories > 0 else 1.0
            starchy = "c" in has or not clear
            for name, ok in (("keto", share <= KETO_SHARE and carbs <= KETO_CARBS if starchy else carbs <= KETO_CARBS or share <= TINY_SHARE),
                             ("low_carb", carbs <= LOW_CARBS and (not starchy or share <= LOW_SHARE)),
                             ("low_calorie", 0 < calories <= FEW_CALORIES and category not in _NO_MEAL),
                             ("high_protein", protein >= MUCH_PROTEIN)):
                fits.discard(name)
                if ok:
                    fits.add(name)
    if category in _DOUGH and not has & set("cg") and not _INSTEAD.search(f"{title} {' '.join(both)}".lower().replace("\u200c", " ")):
        fits -= {"keto", "low_carb", "gluten_free", "carnivore", "keto_carnivore", "paleo", "low_calorie"}
    if category in _DOUGH | {"dessert"} and not has & set("cg"):
        fits -= {"egg_free", "nut_free"}  # nor about what else was in it
    if "carnivore" in fits:
        fits.add("keto_carnivore")
    if each and "keto" not in fits:
        fits.discard("keto_carnivore")  # the onions added up
    if "carnivore" in fits or "keto" in fits:
        fits.add("low_carb")
    if "vegan" in fits:
        fits |= {"vegetarian", "dairy_free"}
    if "vegetarian" in fits:
        fits.add("pescatarian")
    return valid(list(fits)), "rules" if clear else ("ai" if said is not None else "unclear")


def _json(text, default):
    try:
        return json.loads(text) if text else default
    except ValueError:
        return default


def _in_english(row) -> dict[str, str]:
    """What this recipe's ingredient lines say in English, as far as anything here tells."""
    from . import translate  # which itself needs the AI, and that the diets

    found = {}
    for item in (_json(row["nutrition_estimate"], None) or {}).get("items") or []:
        if isinstance(item, dict) and item.get("name"):
            found[str(item.get("text") or "")] = str(item["name"])
    found.update({line: said for line, said in _asked(row).items() if said})
    if kept := translate.saved(row, "en"):
        for line, said in zip(_json(row["ingredients"], []), kept.get("ingredients") or []):
            found[str(line.get("text", "")).strip()] = str(said.get("text") or "")
    return found


def _asked(row) -> dict[str, str]:
    kept = _json(row["diets_foods"], {})
    return {str(line): str(said) for line, said in kept.items()} if isinstance(kept, dict) else {}


def unknown(row, english: dict[str, str] | None = None) -> list[str]:
    """The ingredient lines of a recipe in another language that this file can't place: the AI is asked what they are."""
    lines = [str(item.get("text", "")).strip() for item in _json(row["ingredients"], []) if isinstance(item, dict)]
    lines = [line for line in lines if line]
    english = _in_english(row) if english is None else english
    found = [line for line in lines if _kind(line, english.get(line, "")) is None]
    written = language.of(row)
    return found if written not in ("", "en") or (not written and len(found) * 2 > len(lines)) else []


def refresh(recipe_id: int, forget_ai: bool = False) -> None:
    """Works a recipe's diets out again, after its ingredients or nutrition changed. [forget_ai]: what the AI said was
    about other ingredients."""
    row = db.one("SELECT * FROM recipes WHERE id = ?", (recipe_id,))
    if row is None or row["diets_from"] == "you":
        return
    said = None if forget_ai or row["diets_ai"] is None else valid(row["diets_ai"])
    english = _in_english(row)
    diets, how = work_out(_json(row["ingredients"], []), _json(row["nutrition_estimate"], None), said,
                          row["title"], row["category"], english)
    if how == "ai" and set(unknown(row, english)) - set(_asked(row)):
        how = "unclear"  # it said which diets, not yet what the lines are, and that tells better
    db.execute("UPDATE recipes SET diets = ?, diets_from = ?, diets_ai = ? WHERE id = ? AND diets_from != 'you'",
               (json.dumps(diets), how, None if said is None else json.dumps(said), recipe_id))


def words(diets) -> str:
    return ", ".join(NAMES[name] for name in valid(diets))
