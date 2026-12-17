import 'package:dishstash/util/format.dart';
import 'package:dishstash/util/ingredients.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('scales the amount at the start of an ingredient', () {
    expect(scaleIngredient('1 1/2 cups plain flour', 2), '3 cups plain flour');
    expect(scaleIngredient('1 cup milk', 2), '2 cups milk');
    expect(scaleIngredient('2 cups milk', 0.5), '1 cup milk');
    expect(scaleIngredient('200g butter, softened', 1.5), '300g butter, softened');
    expect(scaleIngredient('½ tsp salt', 3), '1½ tsp salt');
    expect(scaleIngredient('1-2 cloves garlic', 2), '2–4 cloves garlic');
    expect(scaleIngredient('Salt to taste', 4), 'Salt to taste');
    expect(scaleIngredient('3 eggs', 1), '3 eggs');
  });

  test('reads fractions the way cooks write them', () {
    expect(parseNumber('1 1/2'), 1.5);
    expect(parseNumber('1½'), 1.5);
    expect(parseNumber('0,5'), 0.5);
    expect(parseNumber('abc'), isNull);
    expect(formatAmount(0.25, 'cup'), '¼');
    expect(formatAmount(2 / 3, 'cup'), '⅔');
    expect(formatAmount(1250, 'g'), '1250');
  });

  test('finds the link in shared text', () {
    expect(firstUrl('Check this out! https://www.instagram.com/reel/ABC123/?igsh=xyz.'), 'https://www.instagram.com/reel/ABC123/?igsh=xyz');
    expect(firstUrl('no link here'), isNull);
  });

  test('labels weeks and days', () {
    final monday = startOfWeek(DateTime(2026, 12, 17));
    expect(dayKey(monday), '2026-12-14');
    expect(dayLabel(DateTime(2026, 12, 17)), 'Thu 17 Dec');
    expect(weekLabel(monday), '14–20 Dec');
  });
}
