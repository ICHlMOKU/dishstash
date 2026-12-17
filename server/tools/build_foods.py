"""Builds the food table nutrition is worked out from, when the server image is built.

Source: USDA FoodData Central, SR Legacy (April 2018), public domain (CC0 1.0). About 7,800 foods with their
nutrients per 100 g. The output is a small gzipped JSON list, one row per food:
[fdc_id, description, kcal, protein_g, fat_g, carbs_g, fiber_g, sugar_g, sodium_mg]

Usage: python build_foods.py OUTPUT.json.gz [ZIP_URL_OR_PATH]
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import sys
import urllib.request
import zipfile

SR_LEGACY_CSV = "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip"

# Which nutrient each column is, by the names FoodData Central gives them (nutrient.csv).
COLUMNS = ("kcal", "protein", "fat", "carbs", "fiber", "sugar", "sodium")
REQUIRED = ("kcal", "protein", "fat", "carbs")


def which_column(name: str, unit: str) -> str | None:
    name = name.strip()
    unit = unit.strip().upper()
    if name == "Energy" and unit == "KCAL":
        return "kcal"
    if name == "Protein":
        return "protein"
    if name == "Total lipid (fat)":
        return "fat"
    if name == "Carbohydrate, by difference":
        return "carbs"
    if name == "Fiber, total dietary":
        return "fiber"
    if name.startswith("Sugars, total"):
        return "sugar"
    if name == "Sodium, Na":
        return "sodium"
    return None


def _read(archive: zipfile.ZipFile, basename: str):
    matches = [n for n in archive.namelist() if n.rsplit("/", 1)[-1] == basename]
    if not matches:
        raise SystemExit(f"{basename} is not in the download")
    with archive.open(matches[0]) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))


def build(archive: zipfile.ZipFile, minimum: int = 5000) -> list[list]:
    column_of: dict[str, str] = {}
    for row in _read(archive, "nutrient.csv"):
        column = which_column(row["name"], row["unit_name"])
        if column and column not in column_of.values():
            column_of[row["id"]] = column
    missing = [c for c in REQUIRED if c not in column_of.values()]
    if missing:
        raise SystemExit(f"nutrient.csv has no {', '.join(missing)}")

    foods: dict[str, dict] = {}
    for row in _read(archive, "food.csv"):
        foods[row["fdc_id"]] = {"description": row["description"].strip()}

    for row in _read(archive, "food_nutrient.csv"):
        column = column_of.get(row["nutrient_id"])
        food = foods.get(row["fdc_id"])
        if column and food is not None and row["amount"] not in ("", None):
            food[column] = round(float(row["amount"]), 2)

    table = []
    for fdc_id, food in foods.items():
        if "kcal" not in food or not food["description"]:
            continue
        table.append([int(fdc_id), food["description"]] + [food.get(c, 0) for c in COLUMNS])
    table.sort(key=lambda row: row[1])
    if len(table) < minimum:
        raise SystemExit(f"only {len(table)} foods were read; the download looks wrong")
    return table


def main() -> None:
    output = sys.argv[1]
    source = sys.argv[2] if len(sys.argv) > 2 else SR_LEGACY_CSV
    if source.startswith("http"):
        with urllib.request.urlopen(source, timeout=300) as response:
            data = response.read()
    else:
        with open(source, "rb") as handle:
            data = handle.read()
    table = build(zipfile.ZipFile(io.BytesIO(data)))
    with gzip.open(output, "wt", encoding="utf-8") as out:
        json.dump(table, out, separators=(",", ":"))
    print(f"{len(table)} foods written to {output}")


if __name__ == "__main__":
    main()
