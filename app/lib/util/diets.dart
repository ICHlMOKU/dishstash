/// The diets the server works out for each recipe from its ingredients (server: diets.py), with names and pictures.
/// A recipe can fit several, unlike a category.
library;

import '../api/models.dart';

const dietNames = {
  'carnivore': 'Carnivore',
  'keto': 'Keto',
  'low_carb': 'Low carb',
  'high_protein': 'High protein',
  'mediterranean': 'Mediterranean',
  'vegetarian': 'Vegetarian',
  'vegan': 'Vegan',
  'gluten_free': 'Gluten free',
  'dairy_free': 'Dairy free',
};

/// What it takes to be in each, for a diet that is still empty.
const dietMeanings = {
  'carnivore': 'only meat, fish, eggs, butter and cheese, with salt and dry spices. Even a little onion keeps a recipe out.',
  'keto': '10 g of carbs or less per serving, and no bread, rice, pasta or sugar to speak of.',
  'low_carb': '25 g of carbs or less per serving.',
  'high_protein': '30 g of protein or more per serving. Tap Nutrition on a recipe first, so Dishstash knows.',
  'mediterranean': 'vegetables with olive oil, fish, beans or nuts, and no red meat, butter, cream or added sugar. Chicken is fine.',
  'vegetarian': 'no meat or fish.',
  'vegan': 'nothing from animals.',
  'gluten_free': 'no wheat, barley, rye or oats.',
  'dairy_free': 'no milk, butter, cheese, yoghurt or cream.',
};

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
