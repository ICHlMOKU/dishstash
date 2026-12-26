/// The diets the server works out for each recipe from its ingredients (server: diets.py), with names and pictures.
/// A recipe can fit several, unlike a category.
library;

import '../api/models.dart';

const dietNames = {
  'carnivore': 'Carnivore',
  'keto': 'Keto',
  'low_carb': 'Low carb',
  'high_protein': 'High protein',
  'vegetarian': 'Vegetarian',
  'vegan': 'Vegan',
  'gluten_free': 'Gluten free',
  'dairy_free': 'Dairy free',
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
