import 'package:dishstash/util/step_foods.dart';
import 'package:flutter_test/flutter_test.dart';

List<String> _named(String step, List<String> lines) => [for (final food in foodsIn(step, lines)) '${step.substring(food.start, food.end)}: ${food.lines.join(',')}'];

const _pizza = ['28 oz top sirloin steak, raw', '350 g self-rising flour', '350 g nonfat plain Greek yogurt', '1 red bell pepper', '1 tsp salt', '½ tsp black pepper', '1 tbsp olive oil', '2 cloves garlic', '1 tsp garlic powder', '200 g mozzarella cheese'];
const _bake = ['1 tsp baking powder', '2 tbsp unsalted butter', '2 tbsp peanut butter', '3 large eggs', '2 tomatoes', '1 tbsp tomato paste', '300 ml chicken broth', '4 oz cream cheese', '1 cup heavy cream', '2 tbsp soy sauce', '1 tbsp lemon juice', 'Salt and pepper to taste'];

void main() {
  test('the ingredients a step names', () {
    expect(_named('Thinly shave the sirloin against the grain.', _pizza), ['sirloin: 0']);
    expect(_named('Season the steak with salt and pepper.', _pizza), ['steak: 0', 'salt: 4', 'pepper: 5']);
    expect(_named('Slice the red bell pepper and cook it until softened.', _pizza), ['red bell pepper: 3']);
    expect(_named('Mix the self-rising flour and nonfat Greek yogurt until a dough forms.', _pizza), ['self-rising flour: 1', 'nonfat Greek yogurt: 2']);
    expect(_named('Fry the garlic in the oil, then add the garlic powder.', _pizza), ['garlic: 7', 'oil: 6', 'garlic powder: 8']);
    expect(_named('Top with the cheese.', _pizza), ['cheese: 9']);
    expect(_named('Top with Mozzarella.', _pizza), ['Mozzarella: 9']);
  });

  test('a word that only looks like one', () {
    expect(_named('Put it on a baking sheet and bake until golden brown.', _bake), []);
    expect(_named('Sift in the baking powder.', _bake), ['baking powder: 0']);
    expect(_named('Melt the butter and beat in the eggs.', _bake), ['butter: 1', 'eggs: 3']);
    expect(_named('Stir in the peanut butter.', _bake), ['peanut butter: 2']);
    expect(_named('Add the chicken and stir until creamy.', _bake), []);
    expect(_named('Chop the tomato, stir in the tomato paste and the broth.', _bake), ['tomato: 4', 'tomato paste: 5', 'broth: 6']);
    expect(_named('Beat the cream cheese, then whip the cream.', _bake), ['cream cheese: 7', 'cream: 8']);
    expect(_named('Simmer the sauce with the soy sauce and lemon juice.', _bake), ['soy sauce: 9', 'lemon juice: 10']);
    expect(_named('Add a little lemon zest.', _bake), []);
    expect(_named('Add a little lemon zest.', const ['1 lemon']), ['lemon: 0']);
    expect(_named('Season with salt and pepper.', _bake), ['salt and pepper: 11']);
  });

  test('foods in other languages', () {
    expect(_named('Die Zwiebel fein hacken und in Butter braten.', const ['1 Zwiebel', '2 EL Butter', '250 g Mehl']), ['Zwiebel: 0', 'Butter: 1']);
    expect(_named('Dorar el ajo en el aceite.', const ['2 dientes de ajo', '3 cucharadas de aceite']), ['ajo: 0', 'aceite: 1']);
    expect(_named('', const ['1 onion']), []);
    expect(_named('Stir well.', const []), []);
  });

  test('the salt of this part of the recipe', () {
    const lines = ['1 tsp salt', '2 tsp salt'], groups = ['Dough', 'Sauce'];
    expect(foodsIn('Add the salt', lines, group: 'Sauce', groups: groups).single.lines, [1]);
    expect(foodsIn('Add the salt', lines, groups: groups).single.lines, [0, 1]);
  });

  test('the amount first, the name after that', () {
    const steps = ['Season the steak with salt.', 'Cook the steak with the paprika.'];
    const lines = ['795 g sirloin steak', 'Salt to taste', '1 tsp smoked paprika'];
    final foods = [for (final step in steps) foodsIn(step, lines)];
    final needs = needsOf(steps, foods, lines, const ['meat', 'salt', 'bowl']);
    expect([for (final need in needs[0]) need.label], ['795 g', 'Salt']);
    expect([for (final need in needs[1]) need.label], ['Steak', '1 tsp paprika']);
    final both = needsOf(['Add salt and pepper.'], [foodsIn('Add salt and pepper.', ['1 tsp salt', '2 tsp black pepper'])], ['1 tsp salt', '2 tsp black pepper'], const ['salt', 'salt']);
    expect([for (final need in both[0]) need.label], ['1 tsp salt', '2 tsp pepper'], reason: 'the same picture twice');
  });
}
