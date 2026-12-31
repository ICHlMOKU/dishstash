import 'package:dishstash/util/format.dart';
import 'package:dishstash/util/ingredient_icons.dart';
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

  test('splits the amount off for the amount column', () {
    expect(splitAmount('800g chicken breast, cubed'), ('800g', 'chicken breast, cubed'));
    expect(splitAmount('2 cups of flour'), ('2 cups', 'flour'));
    expect(splitAmount('¼ tsp ground saffron, bloomed in 2 tbsp hot water'), ('¼ tsp', 'ground saffron, bloomed in 2 tbsp hot water'));
    expect(splitAmount('1 large onion, grated'), ('1', 'large onion, grated'));
    expect(splitAmount('1-2 cloves garlic'), ('1-2 cloves', 'garlic'));
    expect(splitAmount('Salt to taste'), ('', 'Salt to taste'));
    expect(splitAmount('سینه مرغ نصف'), ('', 'سینه مرغ نصف'));
    expect(splitAmount('3'), ('', '3'));
    expect(splitAmount('500 g de patatas'), ('500 g', 'patatas'));
    expect(splitAmount('2 tazas de harina'), ('2 tazas', 'harina'));
    expect(splitAmount("3 spicchi d'aglio"), ('3 spicchi', 'aglio'));
    expect(splitAmount('2 fl oz milk'), ('2 fl oz', 'milk'));
    expect(splitAmount('1 block softened cream cheese'), ('1 block', 'softened cream cheese'));
    expect(splitAmount('1 dash Worcestershire sauce'), ('1 dash', 'Worcestershire sauce'));
    expect(splitAmount('340 g bag frozen chopped spinach'), ('340 g bag', 'frozen chopped spinach'));
    expect(splitAmount('1 (8 oz) block feta, crumbled'), ('1 (8 oz) block', 'feta, crumbled'));
    expect(splitAmount('2 14-oz cans tomatoes'), ('2 14-oz cans', 'tomatoes'));
    expect(splitAmount('2 boxes of pasta'), ('2 boxes', 'pasta'));
    expect(splitAmount('1 loaf sourdough'), ('1 loaf', 'sourdough'));
    expect(splitAmount('1 block'), ('', '1 block'));
    expect(splitAmount('200 g canned tuna'), ('200 g', 'canned tuna'));
    expect(splitAmount('2 blocky potatoes'), ('2', 'blocky potatoes'));
    expect(splitAmount('3 EL Salz'), ('3 EL', 'Salz'));
    expect(splitAmount('1 TL Pfeffer'), ('1 TL', 'Pfeffer'));
    expect(splitAmount('2 Esslöffel Öl'), ('2 Esslöffel', 'Öl'));
    expect(splitAmount('750 gr Hackfleisch'), ('750 gr', 'Hackfleisch'));
    expect(splitAmount('2 Scheiben Käse'), ('2 Scheiben', 'Käse'));
    expect(splitAmount('2 échalotes'), ('2', 'échalotes'));
    expect(scaleIngredient('3 EL Salz', 2), '6 EL Salz');
    expect(scaleIngredient('1 block cream cheese', 2), '2 blocks cream cheese');
    expect(scaleIngredient('1 loaf bread', 3), '3 loaves bread');
    expect(scaleIngredient('2 dashes hot sauce', 0.5), '1 dash hot sauce');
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

  test('every ingredient gets a picture, in English and in Persian', () {
    const expected = {
      '800g chicken breast, cubed': 'chicken',
      '4 cloves garlic, crushed': 'garlic',
      '2 eggplants': 'eggplant',
      '3 eggs': 'egg',
      '500 ml chicken stock': 'broth',
      '2 tbsp tomato paste': 'jar',
      'Salt and pepper to taste': 'salt',
      '1 red capsicum': 'bell_pepper',
      '2 tbsp peanut butter': 'nuts',
      'نصف یک سینه مرغ کامل و یک عدد ران کامل': 'chicken',
      'جعفری یک فنجون خرد شده': 'herb',
      'تخم مرغ ۲ عدد': 'egg',
      'سیب زمینی ۳ عدد': 'potato',
      'آب لیمو': 'lemon',
      'آب ۲ لیوان': 'water',
      'ماهیچه گوسفندی': 'lamb',
      'جوجه کباب': 'chicken',
      'هلو': 'peach',
      'نان بربری': 'flatbread',
      'به اندازه لازم نمک': 'salt',
      '1 tbsp sugar': 'bowl',
    };
    expected.forEach((line, icon) => expect(ingredientIconName(line), icon, reason: line));
    expect(ingredientIcon('1 onion'), 'assets/ingredients/onion.png');
    expect(ingredientIcon('1,3 kg Rinderoberschale', ['1.3 kg beef topside', '']), ingredientIcon('beef'));
    expect(ingredientIcon('Dings', ['Zeug', '']), ingredientIcon('xyz'));
  });

  test('lines Persian text up on the right', () {
    expect(directionOf('سینه مرغ نصف')?.name, 'rtl');
    expect(directionOf('2 قاشق نمک')?.name, 'rtl');
    expect(directionOf('2 cups flour')?.name, 'ltr');
    expect(directionOf('½ ·'), isNull);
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
