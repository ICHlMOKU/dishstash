import 'ingredients.dart';

/// Which ingredients a step talks about, and where: "Cook the steak in the oil" uses the sirloin steak and the olive oil.
/// The same rules are in server/app/web/logic/step_foods.js.

/// One food named in a step: the letters from [start] to [end], and the ingredient lines it can be.
typedef StepFood = ({int start, int end, List<int> lines});

/// What to show under a step: the ingredient line, and the amount of it or its name.
typedef StepNeed = ({int line, String label});

/// Words that say how, not what.
const plainWords = 'and und et y con mit avec the for with into from des aux del los las les den der die das una uno per della '
    'fresh freshly raw dry dried ground large small medium big ripe cold warm hot boiling room temperature extra virgin '
    'unsalted salted plain nonfat low-fat fat-free full-fat low-moisture reduced-fat lean boneless skinless bone-in skin-on top '
    'chopped sliced diced minced grated shredded crushed peeled cooked cubed softened melted toasted packed heaping level sifted beaten '
    'finely thinly roughly coarsely coarse fine thick thin whole half halved heavy light dark black white red green yellow '
    'golden brown blue purple pink sweet spicy smoked kosher sea instant active self-rising all-purpose baking cooking quality good '
    'your favorite favourite optional more extra each about cup cups tablespoon tablespoons teaspoon teaspoons tbsp tsp '
    'pinch handful bunch';

/// Words that are no food by themselves: "powder" alone is not the garlic powder.
const vagueWords = 'powder sauce paste seed leaf leave clove extract seasoning mix flake slice piece zest juice dressing '
    'sprig stalk stick head cube can jar pack packet bag bottle strip wedge chunk spray topping garnish serving taste';

/// A cut or a kind: in "sirloin steak" both words name it, in "chicken broth" only the last does.
const cutWords = 'steak fillet filet breast thigh wing leg drumstick mince loin tenderloin shoulder belly rib chop roast cutlet '
    'cheese pasta yolk';

final _plain = plainWords.split(' ').toSet(), _vague = vagueWords.split(' ').toSet(), _cuts = cutWords.split(' ').toSet();
final _word = RegExp(r"[\p{L}\p{M}]+(?:['’\u200c-][\p{L}\p{M}]+)*", unicode: true);
final _rest = RegExp(r'\s*(?:\(|,| - | – | for | to | with | in | at |\bplus\b).*$', dotAll: true);
final _parts = RegExp(r' (?:and|or|und|oder|et|ou|y|o|e) |[&+/]');
final _latin = RegExp(r'^[a-z]');
final _between = RegExp(r'^[\s-]+$');

String _one(String word) {
  var w = word.toLowerCase().replaceAll('’', "'");
  if (w.endsWith("'s")) w = w.substring(0, w.length - 2);
  if (w.length > 4 && w.endsWith('ies')) return '${w.substring(0, w.length - 3)}y';
  if (w.length > 4 && w.endsWith('oes')) return w.substring(0, w.length - 2);
  if (w.length > 5 && RegExp(r'(?:ch|sh|ss|x)es$').hasMatch(w)) return w.substring(0, w.length - 2);
  if (w.length > 3 && w.endsWith('s') && !w.endsWith('ss') && !w.endsWith('us')) return w.substring(0, w.length - 1);
  return w;
}

class _Name {
  _Name(String line) {
    var name = splitAmount(line).$2;
    final short = name.replaceFirst(_rest, '');
    if (_foods(short).isNotEmpty) name = short;
    final every = [for (final m in _word.allMatches(name)) _one(m[0]!)];
    all = {for (final w in every) if (w.length > 1) w};
    said = {for (final w in every) if (!_plain.contains(w)) w};
    for (final part in name.split(_parts)) {
      final foods = _foods(part);
      if (foods.isEmpty) continue;
      final sure = [for (final w in foods) if (!_cuts.contains(w)) w];
      final own = sure.isEmpty ? foods.last : sure.last;
      if (own == 'cream' && foods.last == 'cheese') need = 2; // cream cheese is not cream
      heads.add(own);
      names
        ..add(own)
        ..addAll(foods.where(_cuts.contains));
    }
    if (names.isNotEmpty) return;
    // nothing but "baking powder" or "seasoning": it has to be said in full
    need = every.length < 2 ? 1 : 2;
    names.addAll(every.where((w) => w.length > 2));
  }

  static List<String> _foods(String text) => [
        for (final m in _word.allMatches(text))
          if (_one(m[0]!) case final w when w.length > (_latin.hasMatch(w) ? 2 : 1) && !_plain.contains(w) && !_vague.contains(w)) w,
      ];

  /// Every word of it; the ones that aren't just "fresh" or "large"; the ones it's called by; the main one.
  late final Set<String> all, said;
  final names = <String>{}, heads = <String>{};

  /// How many of its words a step has to say in a row.
  var need = 1;
}

/// The foods named in [step], in order. [lines] are the recipe's ingredients in the same language. With [group], the
/// part of the recipe the step is for ("Sauce"), the salt is the sauce's salt when [groups] has one there.
List<StepFood> foodsIn(String step, List<String> lines, {String? group, List<String?> groups = const []}) {
  final names = [for (final line in lines) _Name(line)];
  final words = [for (final m in _word.allMatches(step)) (word: _one(m[0]!), start: m.start, end: m.end)];
  bool joined(int a, int b) => _between.hasMatch(step.substring(words[a].end, words[b].start));
  final found = <StepFood>[];
  var from = 0;
  for (var i = 0; i < words.length; i++) {
    (int, int, int)? best;
    var start = i, end = i;
    var which = <int>[];
    for (var k = 0; k < names.length; k++) {
      final name = names[k];
      if (!name.names.contains(words[i].word)) continue;
      var a = i, b = i;
      while (a > from && name.all.contains(words[a - 1].word) && joined(a - 1, a)) {
        a--;
      }
      while (b + 1 < words.length && name.all.contains(words[b + 1].word) && joined(b, b + 1)) {
        b++;
      }
      if (b - a + 1 < name.need) continue;
      // lemon zest isn't the lemon juice, but it can be the lemon
      if (b + 1 < words.length && _vague.contains(words[b + 1].word) && joined(b, b + 1) && name.all.any(_vague.contains)) continue;
      final told = {for (var n = a; n <= b; n++) words[n].word};
      final score = (b - a + 1, name.heads.contains(words[i].word) ? 1 : 0, -name.said.where((w) => !told.contains(w)).length);
      final than = best == null ? 1 : [score.$1 - best.$1, score.$2 - best.$2, score.$3 - best.$3].firstWhere((d) => d != 0, orElse: () => 0);
      if (than < 0) continue;
      if (than > 0) which = [];
      best = score;
      which.add(k);
      start = a;
      end = b;
    }
    if (which.isEmpty) continue;
    if (group != null && group.isNotEmpty) {
      final here = [for (final k in which) if (k < groups.length && groups[k] == group) k];
      if (here.isNotEmpty) which = here;
    }
    found.add((start: words[start].start, end: words[end].end, lines: which));
    i = end;
    from = end + 1;
  }
  return found;
}

/// What each step needs, as small labels: the amount where an ingredient is used first, its name after that.
/// [shown] are the ingredient lines as they are on the screen, [pictures] the picture of each (the bowl is for a food without one).
List<List<StepNeed>> needsOf(List<String> steps, List<List<StepFood>> foods, List<String> shown, List<String> pictures) {
  final seen = <int>{};
  String capital(String text) => text.isEmpty ? text : text[0].toUpperCase() + text.substring(1);
  return [
    for (var i = 0; i < steps.length; i++)
      () {
        final needs = <({int line, String amount, String name})>[];
        final here = <int>{};
        for (final food in foods[i]) {
          final said = steps[i].substring(food.start, food.end);
          // one word for two lines with the same picture, such as the salt of the dough and of the sauce: no amount, it could be either
          final alike = food.lines.length > 1 && {for (final k in food.lines) pictures[k]}.length == 1;
          for (final k in alike ? [food.lines.first] : food.lines) {
            if (!here.add(k)) continue;
            final amount = alike || seen.contains(k) ? '' : splitAmount(shown[k]).$1;
            needs.add((line: k, amount: amount, name: amount.isNotEmpty && food.lines.length > 1 ? splitAmount(shown[k]).$2 : said));
          }
          seen.addAll(alike ? const [] : food.lines);
        }
        // the amount alone will do when the picture says what it is
        bool clear(int k) => !pictures[k].contains('bowl') && needs.where((need) => pictures[need.line] == pictures[k]).length == 1;
        return [
          for (final (:line, :amount, :name) in needs) (line: line, label: amount.isEmpty ? capital(name) : clear(line) ? amount : '$amount $name'),
        ];
      }(),
  ];
}
