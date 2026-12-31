"""Nutrition: the AI names and weighs each ingredient, the numbers come from the USDA table."""

import io
import json
import sys
import time
import zipfile
from pathlib import Path

import pytest

from app import ai, nutrition

SMALL_TABLE = Path(__file__).resolve().parent / "fixtures" / "foods_small.json.gz"


@pytest.fixture
def small_table(monkeypatch):
    monkeypatch.setattr(nutrition, "FOODS_PATH", SMALL_TABLE)
    monkeypatch.setattr(nutrition, "_foods", None)
    yield
    nutrition._foods = None


def test_search_puts_the_plain_raw_food_first(small_table):
    assert nutrition.search("onion raw")[0].description == "Onions, raw"
    assert nutrition.search("chicken breast raw")[0].description.endswith("meat only, raw")
    assert nutrition.search("chicken breast cooked")[0].description.endswith("cooked, roasted")
    assert nutrition.search("olive oil")[0].description.startswith("Oil, olive")
    assert nutrition.search("") == []


def fake_ai(weighed, picks):
    def chat(prompt, schema, timeout=240.0):
        if schema is nutrition.WEIGH_SCHEMA:
            chat.weigh_prompt = prompt
            return weighed
        chat.pick_prompt = prompt
        return picks
    return chat


def test_per_serving_numbers_come_from_the_table_times_the_grams(small_table, monkeypatch):
    chat = fake_ai(
        {"servings": 9, "items": [
            {"number": 1, "food": "chicken breast raw", "grams": 500},
            {"number": 2, "food": "onion raw", "grams": 150},
            {"number": 3, "food": "olive oil", "grams": 28},
            {"number": 4, "food": "dragon fruit", "grams": 100},
        ]},
        {"picks": [{"number": 1, "choice": 1}, {"number": 2, "choice": 1}, {"number": 3, "choice": 1}]},
    )
    monkeypatch.setattr(ai, "_chat", chat)
    recipe = {
        "title": "Kebab",
        "servings": 2,
        "ingredients": [{"text": "سینه مرغ نیم کیلو"}, {"text": "پیاز ۱ عدد"}, {"text": "2 tbsp olive oil"}, {"text": "1 dragon fruit"}],
    }
    estimate = nutrition.work_out(recipe)
    # chicken 500 g x 120/100 = 600, onion 150 g x 40/100 = 60, oil 28 g x 884/100 = 247.5; total 907.5 for 2 servings
    assert estimate["servings"] == 2  # the recipe's own servings win over the AI's guess
    assert estimate["per_serving"]["kcal"] == 454
    assert estimate["per_serving"]["protein"] == pytest.approx((500 * 22.5 + 150 * 1.1) / 100 / 2, abs=0.1)
    assert estimate["per_serving"]["fat"] == pytest.approx((500 * 2.62 + 150 * 0.1 + 28 * 100) / 100 / 2, abs=0.1)
    assert estimate["per_serving"]["carbs"] == pytest.approx(150 * 9.34 / 100 / 2, abs=0.1)
    assert estimate["daily_percent"] == 23
    assert estimate["matched"] == 3 and estimate["total"] == 4
    assert estimate["items"][0] == {"text": "سینه مرغ نیم کیلو", "name": "chicken breast raw", "food": "Chicken, broilers or fryers, breast, meat only, raw", "grams": 500, "kcal": 600}
    assert estimate["items"][3]["food"] == ""  # not in the table: left out rather than guessed
    assert "Onions, raw" in chat.pick_prompt and "1. سینه مرغ نیم کیلو" in chat.weigh_prompt


def test_the_main_food_isnt_left_out_because_its_exact_name_isnt_in_the_table(small_table, monkeypatch):
    asked = []

    def chat(prompt, schema, timeout=240.0):
        if schema is nutrition.WEIGH_SCHEMA:
            return {"servings": 4, "items": [{"number": 1, "food": "chicken leg raw", "grams": 1300}, {"number": 2, "food": "onion raw", "grams": 150},
                                             {"number": 3, "food": "olive pickled", "grams": 20}]}
        asked.append(prompt)
        if "nearest" in prompt:
            line = next(line for line in prompt.splitlines() if "breast, meat only, raw" in line)
            return {"picks": [{"number": 1, "choice": int(line.split(".")[0])}, {"number": 2, "choice": 0}]}
        return {"picks": [{"number": 1, "choice": 0}, {"number": 2, "choice": 1}, {"number": 3, "choice": 0}]}

    monkeypatch.setattr(ai, "_chat", chat)
    recipe = {"title": "Spit", "servings": 4, "ingredients": [{"text": "1,3 kg Hähnchen"}, {"text": "1 Zwiebel"}, {"text": "Oliven"}]}
    estimate = nutrition.work_out(recipe)
    assert len(asked) == 2 and "chicken leg raw" in asked[1] and "2. onion raw" not in asked[1] and "3. olive pickled" not in asked[1]
    assert estimate["per_serving"]["kcal"] == round((1300 * 1.2 + 150 * 0.4) / 4) and estimate["matched"] == 2
    assert nutrition.left_out(estimate) == []  # the olives are too few to matter
    # nothing in the table is like it: then it says so
    monkeypatch.setattr(ai, "_chat", lambda prompt, schema, timeout=0: chat(prompt.replace("nearest", ""), schema))
    estimate = nutrition.work_out(recipe)
    assert [item["text"] for item in nutrition.left_out(estimate)] == ["1,3 kg Hähnchen"] and estimate["items"][0]["grams"] == 1300


def test_without_servings_the_ai_count_is_used(small_table, monkeypatch):
    monkeypatch.setattr(ai, "_chat", fake_ai(
        {"servings": 4, "items": [{"number": 1, "food": "rice raw", "grams": 400}]},
        {"picks": [{"number": 1, "choice": 1}]},
    ))
    estimate = nutrition.work_out({"title": "Rice", "servings": None, "ingredients": [{"text": "2 cups rice"}]})
    assert estimate["servings"] == 4 and estimate["per_serving"]["kcal"] == 365


def test_the_food_table_is_built_from_the_usda_download():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import build_foods

    files = {
        "FoodData_Central_sr_legacy_food_csv_2018-04/nutrient.csv":
            "id,name,unit_name,nutrient_nbr,rank\n1003,Protein,G,203,600\n1004,Total lipid (fat),G,204,800\n"
            "1005,\"Carbohydrate, by difference\",G,205,1110\n1008,Energy,KCAL,208,300\n1062,Energy,kJ,268,400\n"
            "1093,\"Sodium, Na\",MG,307,5800\n",
        "FoodData_Central_sr_legacy_food_csv_2018-04/food.csv":
            "fdc_id,data_type,description,food_category_id,publication_date\n170000,sr_legacy_food,\"Onions, raw\",11,2019-04-01\n"
            "170001,sr_legacy_food,No energy listed,11,2019-04-01\n",
        "FoodData_Central_sr_legacy_food_csv_2018-04/food_nutrient.csv":
            "id,fdc_id,nutrient_id,amount\n1,170000,1008,40\n2,170000,1062,166\n3,170000,1003,1.1\n4,170000,1004,0.1\n"
            "5,170000,1005,9.34\n6,170000,1093,4\n7,170001,1003,1\n",
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    table = build_foods.build(zipfile.ZipFile(io.BytesIO(buffer.getvalue())), minimum=1)
    assert table == [[170000, "Onions, raw", 40.0, 1.1, 0.1, 9.34, 0, 0, 4.0]]  # kcal, not kJ; foods without energy left out
