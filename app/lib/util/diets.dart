/// The diets the server works out for each recipe from its ingredients (server: diets.py), with names and pictures.
/// A recipe can fit several, unlike a category.
library;

import '../api/models.dart';

const dietNames = {
  'carnivore': 'Carnivore',
  'keto_carnivore': 'Keto carnivore',
  'keto': 'Keto',
  'low_carb': 'Low carb',
  'low_calorie': 'Low calorie',
  'high_protein': 'High protein',
  'paleo': 'Paleo',
  'mediterranean': 'Mediterranean',
  'pescatarian': 'Pescatarian',
  'vegetarian': 'Vegetarian',
  'vegan': 'Vegan',
  'gluten_free': 'Gluten free',
  'dairy_free': 'Dairy free',
  'egg_free': 'Egg free',
  'nut_free': 'Nut free',
  'no_pork_alcohol': 'No pork or alcohol',
};

/// What it takes to be in each, for a diet that is still empty.
const dietMeanings = {
  'carnivore': 'only meat, fish, eggs, butter and cheese, with salt and dry spices. Even a little onion keeps a recipe out.',
  'keto_carnivore': 'meat, fish and eggs with only a little onion, garlic, herbs, lemon or oil for taste. Grilled kebabs fit.',
  'keto': '10 g of carbs or less per serving, and no bread, rice, pasta or sugar to speak of.',
  'low_carb': '25 g of carbs or less per serving.',
  'low_calorie': 'a meal of 400 kcal or less per serving. Tap Nutrition on a recipe first, so Dishstash knows.',
  'high_protein': '30 g of protein or more per serving. Tap Nutrition on a recipe first, so Dishstash knows.',
  'paleo': 'meat, fish, eggs, vegetables, fruit and nuts, and no grains, beans, dairy, potatoes or sugar.',
  'mediterranean': 'vegetables with olive oil, fish, beans or nuts, and no red meat, butter, cream or added sugar. Chicken is fine.',
  'pescatarian': 'no meat or chicken. Fish, eggs and dairy are fine.',
  'vegetarian': 'no meat or fish.',
  'vegan': 'nothing from animals.',
  'gluten_free': 'no wheat, barley, rye or oats.',
  'dairy_free': 'no milk, butter, cheese, yoghurt or cream.',
  'egg_free': 'no eggs, mayonnaise or other foods made with egg.',
  'nut_free': 'no nuts or peanuts, nor foods made with them.',
  'no_pork_alcohol': 'no pork, ham or bacon, and no wine, beer or spirits.',
};

/// Shown with the recipes of a diet people can depend on: Dishstash only reads the ingredients.
const dietWarnings = {
  'gluten_free': _labels,
  'dairy_free': _labels,
  'egg_free': _labels,
  'nut_free': _labels,
  'no_pork_alcohol': 'Not a halal check: a recipe can\'t say how the meat was prepared.',
};
const _labels = 'Check the label if you have an allergy. A food can contain traces the recipe doesn\'t mention.';

String dietPicture(String diet) => 'assets/diets/$diet.png';

/// The diets these recipes fit and how many fit each, always in the same order.
List<(String, int)> dietsOf(List<RecipeSummary> recipes) => [
      for (final diet in dietNames.keys)
        if (recipes.where((recipe) => recipe.diets.contains(diet)).length case final count when count > 0) (diet, count),
    ];

/// For a small button: "Diets", "Keto", "Keto +2".
String dietsLabel(List<String> diets) {
  if (diets.isEmpty) return 'Diets';
  final first = dietNames[diets.first]!;
  return diets.length == 1 ? first : '$first +${diets.length - 1}';
}
