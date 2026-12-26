/// The kinds of dishes the server sorts recipes into by itself (server: categories.py), with their names and pictures.
library;

import '../api/models.dart';

const categoryNames = {
  'rice': 'Rice',
  'kebab': 'Kebabs',
  'stew': 'Stews & curries',
  'soup': 'Soups',
  'pizza': 'Pizza',
  'pasta': 'Pasta & noodles',
  'burger': 'Burgers & sandwiches',
  'bread': 'Breads',
  'sauce': 'Sauces & dips',
  'salad': 'Salads',
  'chicken': 'Chicken',
  'meat': 'Meat',
  'seafood': 'Fish & seafood',
  'egg': 'Eggs & breakfast',
  'vegetable': 'Vegetables',
  'snack': 'Starters & snacks',
  'dessert': 'Cakes & sweets',
  'drink': 'Drinks',
  'pickle': 'Pickles & jams',
  'other': 'Other',
};

String categoryPicture(String category) => 'assets/categories/$category.png';

/// The categories these recipes are in and how many each has, the fullest first and "Other" last. One the app doesn't
/// know (a newer server) counts as "Other"; a server from before categories gives none.
List<(String, int)> categoriesOf(List<RecipeSummary> recipes) {
  final counts = <String, int>{};
  for (final recipe in recipes) {
    final category = recipe.category;
    if (category.isNotEmpty) counts[category] = (counts[category] ?? 0) + 1;
  }
  final order = categoryNames.keys.toList();
  final found = [for (final MapEntry(key: category, value: count) in counts.entries) (category, count)];
  found.sort((a, b) {
    if (a.$1 == 'other' || b.$1 == 'other') return a.$1 == 'other' ? 1 : -1;
    return a.$2 != b.$2 ? b.$2.compareTo(a.$2) : order.indexOf(a.$1).compareTo(order.indexOf(b.$1));
  });
  return found;
}
