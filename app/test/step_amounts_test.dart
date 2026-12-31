import 'package:dishstash/api/models.dart';
import 'package:dishstash/util/ingredients.dart';
import 'package:dishstash/util/step_amounts.dart';
import 'package:dishstash/util/units.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  String metric(String text, {double factor = 1}) => showStep(text, factor: factor, units: Units.metric);
  String us(String text, {double factor = 1}) => showStep(text, factor: factor, units: Units.us);
  String scaled(String text, double factor) => showStep(text, factor: factor);

  test('amounts in a step follow metric and US, like the ingredient list', () {
    // Armin's example, 19 Dec: "5 pound of ground beef" should read 2.25 kg in metric
    expect(metric('Brown 5 pounds of ground beef in a large pot, then drain.'),
        'Brown 2.25 kg of ground beef in a large pot, then drain.');
    expect(us('Add 500g beef and stir.'), 'Add 1 lb beef and stir.');
    expect(metric('Add 1-2 tbsp olive oil and 1 1/2 cups water.'), 'Add 15–30 ml olive oil and 350 ml water.',
        reason: 'a range, and liquids in millilitres');
    expect(us('Stir in 1,500 g flour'), 'Stir in 3¼ lb flour', reason: 'a thousands comma is one number');
    expect(metric('Open a 14-oz can of tomatoes.'), 'Open a 395 g can of tomatoes.');
    expect(metric('Bake at 350°F for 1 hour.'), 'Bake at 175°C for 1 hour.', reason: 'temperatures still follow');
    expect(metric('Add 500 g beef'), 'Add 500 g beef', reason: 'already metric');
  });

  test('amounts in a step follow the servings', () {
    expect(scaled('Brown 5 pounds of ground beef.', 2), 'Brown 10 pounds of ground beef.');
    expect(scaled('Brown 5 pounds of ground beef.', 0.2), 'Brown 1 pound of ground beef.', reason: 'one pound, not pounds');
    expect(scaled('Whisk in 1 cup sugar.', 2), 'Whisk in 2 cups sugar.');
    expect(scaled('Open a 14-oz can of tomatoes.', 2), 'Open a 28-oz can of tomatoes.', reason: 'stays joined to what it describes');
    expect(metric('Brown 5 pounds of ground beef.', factor: 0.5), 'Brown 1.15 kg of ground beef.', reason: 'both at once');
  });

  test('numbers that are not amounts stay as written', () {
    const step = 'Cook for 10 minutes, cut into 4 pieces and add 2 large eggs.';
    expect(scaled(step, 2), step);
    expect(metric(step, factor: 3), step);
    expect(scaled('Thread onto 8 skewers', 2), 'Thread onto 8 skewers');
    expect(showStep('Brown 5 pounds of beef.'), 'Brown 5 pounds of beef.', reason: 'as written, same servings');
  });

  test('Persian steps, in their own digits and words', () {
    expect(us('۵۰۰ گرم گوشت چرخ کرده را با پیاز تفت دهید.'), '۱ پوند گوشت چرخ کرده را با پیاز تفت دهید.');
    expect(scaled('۵۰۰ گرم گوشت چرخ کرده را تفت دهید.', 2), '۱۰۰۰ گرم گوشت چرخ کرده را تفت دهید.');
    expect(scaled('آب گرم را بریزید.', 2), 'آب گرم را بریزید.', reason: '"گرم" here is warm, not grams');
  });

  test('scaled ingredient lines read right in the singular and plural', () {
    expect(scaleIngredient('1 pound ground beef', 2), '2 pounds ground beef');
    expect(scaleIngredient('2 Cups flour', 0.5), '1 Cup flour');
    expect(scaleIngredient('2 tablespoons butter', 0.5), '1 tablespoon butter');
    expect(scaleIngredient('1 lb beef', 2), '2 lb beef', reason: 'short forms stay');
  });

  group('nutrition for what is being cooked', () {
    final perServing = NutritionEstimate(kcal: 412, protein: 46, fat: 18, carbs: 9, servings: 4, dailyPercent: 21);

    test('more servings: the same per serving, more for the whole recipe', () {
      final eight = perServing.forCooking(factor: 2, servings: 8);
      expect(eight.kcal, 412);
      expect(eight.servings, 8);
      expect(eight.wholeKcal, 3296);
      expect(eight.dailyPercent, 21);
    });

    test('for one: twice the recipe is for two', () {
      final whole = NutritionEstimate(kcal: 1000, protein: 50, fat: 40, carbs: 100, dailyPercent: 50);
      final doubled = whole.forCooking(factor: 2);
      expect(doubled.kcal, 1000);
      expect(doubled.wholeKcal, 2000);
      expect(doubled.servings, 2);
    });

    test('a recipe that does not say its servings: per serving, as many as the AI made of it', () {
      expect(perServing.forCooking(factor: 1).kcal, 412);
      final doubled = perServing.forCooking(factor: 2);
      expect((doubled.kcal, doubled.servings, doubled.wholeKcal), (412, 8, 3296));
      final half = perServing.forCooking(factor: 0.5);
      expect((half.kcal, half.servings), (412, 2));
    });

    test('the same servings: unchanged', () {
      expect(identical(perServing.forCooking(factor: 1, servings: 4), perServing), isTrue);
    });
  });
}
