"""One real-looking caption per language, read without AI: every ingredient, every step, the servings.

With an AI switched on any language is read by the AI; these make sure the basic reader works on its own too.
"""

import pytest

from app import ingredients, text_parser
from app.parts import has_several_parts, split_parts

CAPTIONS = {
    "spanish": """Tortilla de patatas 🥔
Ingredientes (4 personas):
- 4 huevos
- 500 g de patatas
- 1 cebolla
- 100 ml de aceite de oliva
- 1 pizca de sal
Preparación:
1. Pela y corta las patatas en láminas finas.
2. Fríe las patatas y la cebolla en el aceite a fuego medio.
3. Bate los huevos, mezcla con las patatas y cuaja la tortilla por ambos lados.
Consejos:
Déjala reposar 5 minutos antes de servir.""",
    "french": """Crêpes faciles
Ingrédients pour 4 personnes :
250 g de farine
4 œufs
500 ml de lait
2 cuillères à soupe de sucre
1 pincée de sel
50 g de beurre fondu
Préparation :
Mélangez la farine, le sucre et le sel dans un saladier.
Ajoutez les œufs puis le lait petit à petit en fouettant.
Faites cuire les crêpes dans une poêle chaude beurrée.
Astuces :
Laissez reposer la pâte une heure.""",
    "german": """Pfannkuchen
Zutaten für 4 Personen:
200 g Mehl
3 Eier
400 ml Milch
1 EL Zucker
1 Prise Salz
Zubereitung:
Mehl, Zucker und Salz in einer Schüssel mischen.
Eier und Milch dazugeben und glatt rühren.
Den Teig portionsweise in einer heißen Pfanne backen.
Tipps:
Den Teig 30 Minuten ruhen lassen.""",
    "italian": """Pasta aglio e olio
Ingredienti per 2 persone:
200 g di spaghetti
3 spicchi d'aglio
4 cucchiai di olio extravergine
1 peperoncino
Preparazione:
Cuoci gli spaghetti in abbondante acqua salata.
Soffriggi l'aglio e il peperoncino nell'olio a fuoco basso.
Salta la pasta nel condimento e servi subito.
Consigli:
Tieni da parte un mestolo di acqua di cottura.""",
    "portuguese": """Brigadeiro 🍫
Ingredientes (20 porções):
1 lata de leite condensado
1 colher de sopa de manteiga
2 colheres de sopa de chocolate em pó
Modo de preparo:
Misture tudo numa panela em fogo baixo.
Mexa sem parar até desgrudar do fundo da panela.
Deixe esfriar e enrole as bolinhas.
Dicas:
Unte as mãos com manteiga para enrolar.""",
    "turkish": """Mercimek çorbası
Malzemeler (4 kişilik):
1 su bardağı kırmızı mercimek
1 adet soğan
1 yemek kaşığı salça
2 yemek kaşığı tereyağı
6 su bardağı su
1 çay kaşığı tuz
Yapılışı:
Soğanı tereyağında pembeleşene kadar kavurun.
Salçayı ekleyip bir dakika karıştırın.
Mercimek ve suyu ekleyip 25 dakika pişirin.
İpuçları:
Servis ederken limon sıkın.""",
    "arabic": """شوربة العدس
المكونات (٤ أشخاص):
٢ كوب عدس أحمر
١ بصلة
٢ ملعقة كبيرة زيت زيتون
١ ملعقة صغيرة كمون
٦ أكواب ماء
طريقة التحضير:
نقلي البصل في الزيت حتى يذبل.
نضيف العدس والماء والكمون ونتركه يغلي.
نطهو الشوربة ٢٥ دقيقة ثم نخلطها حتى تصبح ناعمة.
نصائح:
تقدم مع الليمون والخبز المحمص.""",
}

EXPECTED = {
    # language: (ingredient count, step count, servings, a line read for the grocery list, its name and amount)
    "spanish": (5, 3, 4, "500 g de patatas", ("patatas", "500 g")),
    "french": (6, 3, 4, "2 cuillères à soupe de sucre", ("sucre", "2 tbsp")),
    "german": (5, 3, 4, "1 EL Zucker", ("Zucker", "1 tbsp")),
    "italian": (4, 3, 2, "3 spicchi d'aglio", ("aglio", "3 cloves")),
    "portuguese": (3, 3, 20, "1 colher de sopa de manteiga", ("manteiga", "1 tbsp")),
    "turkish": (6, 3, 4, "1 su bardağı kırmızı mercimek", ("kırmızı mercimek", "1 cup")),
    "arabic": (5, 3, 4, "٢ ملعقة كبيرة زيت زيتون", ("زيت زيتون", "2 tbsp")),
}


@pytest.mark.parametrize("language", sorted(CAPTIONS))
def test_caption_is_read_without_ai(language):
    count, step_count, servings, line, grocery = EXPECTED[language]
    recipe = text_parser.parse_text(CAPTIONS[language])
    texts = [item["text"] for item in recipe["ingredients"]]
    assert len(texts) == count, texts
    assert {item["group"] for item in recipe["ingredients"]} == {None}, recipe["ingredients"]
    assert len(recipe["steps"]) == step_count, recipe["steps"]
    assert recipe["servings"] == servings
    assert recipe["notes"], "the tips go to the notes"
    assert recipe["title"] == CAPTIONS[language].splitlines()[0].replace(" 🥔", "").replace(" 🍫", "")
    found = ingredients.to_grocery(line)
    assert (found.name, found.amount) == grocery


@pytest.mark.parametrize("language", sorted(CAPTIONS))
def test_caption_is_one_recipe_for_the_ai(language):
    # one ingredient list, a method and tips: read by the AI in one go, not part by part
    found = split_parts(CAPTIONS[language])
    assert [p.kind for p in found if p.kind == "part"] == ["part"], [(p.name, p.kind) for p in found]
    assert not has_several_parts(found)


def test_a_spanish_caption_with_two_parts():
    caption = "Tacos\nPara la carne:\n500 g de carne molida\n1 cucharadita de comino\nPara la salsa:\n3 tomates\n1 chile\nPreparación:\nCocina la carne."
    found = split_parts(caption)
    assert [(p.name, p.kind) for p in found] == [("carne", "part"), ("salsa", "part"), ("Preparación", "method")]
    assert ingredients.to_grocery("1 el pan").amount == "1", "Spanish 'el' is not the German EL"
