import 'dart:io';

import 'package:dishstash/api/models.dart';
import 'package:dishstash/util/categories.dart';
import 'package:dishstash/util/diets.dart';
import 'package:flutter_test/flutter_test.dart';

RecipeSummary _recipe(String? category) => RecipeSummary.fromJson({'id': 1, 'title': 'x', 'category': ?category});

void main() {
  test('the fullest category first, "Other" last', () {
    final recipes = ['other', 'other', 'other', 'sauce', 'rice', 'rice', 'bread'].map(_recipe).toList();
    expect(categoriesOf(recipes), [('rice', 2), ('bread', 1), ('sauce', 1), ('other', 3)]);
  });

  test('a server from before categories shows none, a newer one its unknown ones as Other', () {
    expect(categoriesOf([_recipe(null)]), isEmpty);
    expect(categoriesOf([_recipe('space food')]), [('other', 1)]);
  });

  test('every category has a picture, and the server knows the same ones', () {
    for (final category in categoryNames.keys) {
      expect(File(categoryPicture(category)).existsSync(), isTrue, reason: category);
    }
    final server = File('../server/app/categories.py').readAsStringSync();
    for (final MapEntry(key: category, value: name) in categoryNames.entries) {
      expect(server, contains('"$category": "$name"'));
    }
  });

  test('diets: several per recipe, in one order, only ones the app knows', () {
    final keto = RecipeSummary.fromJson({'id': 1, 'title': 'x', 'diets': ['gluten_free', 'keto', 'moon']});
    expect(keto.diets, ['keto', 'gluten_free']);
    expect(dietsOf([keto, keto, _recipe('rice')]), [('keto', 2), ('gluten_free', 2)]);
    expect([dietsLabel(const []), dietsLabel(const ['vegan']), dietsLabel(keto.diets)], ['Diets', 'Vegan', 'Keto +1']);
    final server = File('../server/app/diets.py').readAsStringSync();
    for (final MapEntry(key: diet, value: name) in dietNames.entries) {
      expect(File(dietPicture(diet)).existsSync(), isTrue, reason: diet);
      expect(dietMeanings, contains(diet));
      expect(server, contains('"$diet": "$name"'));
    }
  });
}
