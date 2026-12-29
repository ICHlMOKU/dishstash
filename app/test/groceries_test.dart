import 'package:dishstash/api/models.dart';
import 'package:dishstash/util/format.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('a list says which dishes it is for, and one from an older server still opens', () {
    final now = GroceryListDetail.fromJson({
      'id': 1, 'name': 'Groceries', 'role': 'owner', 'items': [
        {'id': 1, 'name': 'rice', 'amount': '2 cups', 'recipe_title': 'Pilaf', 'dishes': [0]},
        {'id': 2, 'name': 'milk', 'dishes': <int>[]},
      ],
      'dishes': [
        {'id': 7, 'title': 'Pilaf', 'image': null},
        {'id': null, 'title': 'Imported'},
      ],
    });
    expect(now.dishes.map((dish) => dish.key), ['7', 'Imported']);
    expect(now.items.first.dishes, [0]);
    final old = GroceryListDetail.fromJson({
      'id': 1, 'name': 'Groceries', 'role': 'owner', 'items': [{'id': 1, 'name': 'rice', 'recipe_title': 'Pilaf'}],
    });
    expect(old.dishes, isEmpty);
    expect(old.items.single.recipeTitle, 'Pilaf');
  });

  test('words read from the right stay apart from their amount', () {
    expect(apart('rice'), 'rice');
    expect(apart('برنج'), '\u2068برنج\u2069');
  });
}
