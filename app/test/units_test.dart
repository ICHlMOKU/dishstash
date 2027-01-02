import 'package:dishstash/util/units.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  String metric(String line, {double factor = 1, double? grams}) =>
      showIngredient(line, factor: factor, units: Units.metric, grams: grams);
  String us(String line, {double factor = 1}) => showIngredient(line, factor: factor, units: Units.us);

  test('as written only scales', () {
    expect(showIngredient('2 tbsp butter', factor: 2), '4 tbsp butter');
    expect(showIngredient('800g chicken breast, cubed'), '800g chicken breast, cubed');
  });

  test('metric: weights to grams, liquids to millilitres, spoons of known things to grams', () {
    // the Salty Canadian, as Armin saved it
    expect(metric('2 tsp instant espresso'), '3.5 g instant espresso');
    expect(metric('2 oz water'), '60 ml water', reason: 'ounces of a liquid are fluid ounces');
    expect(metric('1 pinch salt'), '1 pinch salt');
    expect(metric('1 tsp butter'), '4.5 g butter');
    expect(metric('1 Tbsp maple syrup'), '15 ml maple syrup');
    expect(metric('6 oz milk'), '180 ml milk');

    expect(metric('1 1/2 cups plain flour, sifted'), '190 g plain flour, sifted');
    expect(metric('1 lb ground beef'), '455 g ground beef');
    expect(metric('3 lb potatoes'), '1.35 kg potatoes');
    expect(metric('8 oz cream cheese'), '225 g cream cheese');
    expect(metric('1 cup chicken stock'), '240 ml chicken stock');
    expect(metric('5 cups water'), '1.2 L water');
    expect(metric('1 stick butter'), '115 g butter');
    expect(metric('1-2 cups sugar'), '200–400 g sugar');
    expect(metric('2 fl oz milk'), '60 ml milk');
    expect(metric('2–3 tbsp ranch seasoning'), '18–27 g ranch seasoning');
    expect(metric('1 tsp Italian seasoning'), '1 g Italian seasoning', reason: 'dried herbs, not salt and spices');
    expect(metric('1 cup milk', factor: 2), '470 ml milk', reason: 'scaled first, then converted');
  });

  test("metric: what the table can't weigh", () {
    expect(metric('2 tbsp chopped parsley'), '2 tbsp chopped parsley', reason: 'a spoon stays a spoon');
    expect(metric('2 cups diced onion'), '470 ml diced onion');
    expect(metric('2 cups diced onion', grams: 320), '320 g diced onion', reason: 'the nutrition estimate weighed it');
    expect(metric('200g feta'), '200g feta', reason: 'already metric');
    expect(metric('3 eggs'), '3 eggs');
    expect(metric('Salt to taste'), 'Salt to taste');
    expect(metric('کره ۲۰ گرم'), 'کره ۲۰ گرم');
  });

  test('US: everything that can be weighed in ounces and pounds, liquids in fluid ounces', () {
    expect(us('800g chicken breast, cubed'), '1¾ lb chicken breast, cubed');
    expect(us('1 kg potatoes'), '2¼ lb potatoes');
    expect(us('200 g feta'), '7 oz feta');
    expect(us('500 g plain flour'), '1 lb plain flour');
    expect(us('250 g butter'), '9 oz butter');
    expect(us('20 g butter'), '0.7 oz butter');
    expect(us('10 g salt'), '0.4 oz salt');
    expect(us('100 g sugar'), '3½ oz sugar');
    expect(us('1 cup flour'), '4½ oz flour', reason: 'a cup of flour, weighed');
    expect(us('200 ml milk'), '7 fl oz milk');
    expect(us('2 cups milk'), '16 fl oz milk');
    expect(us('1 l water'), '34 fl oz water');
    expect(us('30 ml olive oil'), '1 fl oz olive oil');
    expect(us('5 ml vanilla extract'), '0.2 fl oz vanilla extract');
    expect(us('2 tbsp chopped parsley'), '2 tbsp chopped parsley', reason: "a spoon of what can't be weighed stays");
    expect(us('6 oz milk'), '6 oz milk', reason: 'already ounces');
    expect(us('400 g chicken', factor: 2), '1¾ lb chicken');
  });

  test('oven temperatures in steps', () {
    expect(showTemperatures('Bake at 180°C for 40 minutes.', Units.us), 'Bake at 350°F for 40 minutes.');
    expect(showTemperatures('Heat the oven to 200 C (fan 180C).', Units.us), 'Heat the oven to 400°F (fan 350°F).');
    expect(showTemperatures('Roast at 425 degrees F until golden.', Units.metric), 'Roast at 220°C until golden.');
    expect(showTemperatures('Cook to 165°F inside.', Units.metric), 'Cook to 74°C inside.');
    expect(showTemperatures('Bake at 180°C.', Units.metric), 'Bake at 180°C.');
    expect(showTemperatures('Bake at 180°C.', Units.asWritten), 'Bake at 180°C.');
    expect(showTemperatures('Add 250 g of flour and 2 cups of milk.', Units.us), 'Add 250 g of flour and 2 cups of milk.');
  });

  test('the saved choice', () {
    expect(Units.fromName('us'), Units.us);
    expect(Units.fromName(null), Units.asWritten);
    expect(Units.fromName('imperial'), Units.asWritten);
  });
}
