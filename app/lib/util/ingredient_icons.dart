/// Which picture goes in front of an ingredient, found from English and Persian words in its name.
/// The pictures are Microsoft's Fluent emoji (MIT licence), kept in assets/ingredients.
library;

/// Checked in order, so the longer or more specific names come first:
/// "eggplant" before "egg", "تخم مرغ" (egg) before "مرغ" (chicken), "سیب زمینی" (potato) before "سیب" (apple),
/// garlic before "clove" (a spice), stock before chicken, "ماهیچه" (lamb shank) before "ماهی" (fish).
/// English words match whole words, also with a plural "s" or "es". Persian words match anywhere in the line,
/// except the short ones marked with "=", which must stand alone ("آب" is water, but it is also inside "آبلیمو").
const List<(String, List<String>)> _icons = [
  ('jar', ['paste', 'tahini', 'mayonnaise', 'mayo', 'mustard', 'jam', 'ketchup', 'sauce', 'syrup', 'vinegar',
      '=رب', 'سس', 'مایونز', 'خردل', 'سرکه', 'مربا', 'ارده']),
  ('can', ['canned', 'tinned', 'کنسرو']),
  ('broth', ['stock', 'broth', 'bouillon', 'آب مرغ', 'آب گوشت', 'عصاره']),
  ('eggplant', ['eggplant', 'aubergine', 'بادمجان', 'بادنجان']),
  ('egg', ['egg', 'yolk', 'تخم مرغ', 'تخم‌مرغ', 'زرده']),
  ('sweet_potato', ['sweet potato', 'yam']),
  ('potato', ['potato', 'سیب زمینی', 'سیب‌زمینی', 'سیبزمینی']),
  ('green_apple', ['green apple', 'granny smith', 'سیب سبز']),
  ('apple', ['apple', 'pomegranate', 'سیب', 'انار']),
  ('bell_pepper', ['bell pepper', 'capsicum', 'red pepper', 'green pepper', 'yellow pepper', 'فلفل دلمه', 'فلفل‌دلمه']),
  ('hot_pepper', ['chilli', 'chili', 'chile', 'jalapeño', 'jalapeno', 'cayenne', 'فلفل قرمز', 'فلفل تند', 'فلفل سبز', 'پول بیبر']),
  ('garlic', ['garlic', 'سیر']),
  ('onion', ['onion', 'shallot', 'scallion', 'spring onion', 'leek', 'پیاز', 'تره']),
  ('ginger', ['ginger', 'زنجبیل']),
  ('chocolate', ['chocolate', 'cocoa', 'cacao', 'شکلات', 'کاکائو']),
  ('salt', ['salt', 'pepper', 'spice', 'cumin', 'turmeric', 'paprika', 'cinnamon', 'saffron', 'cardamom', 'nutmeg',
      'clove', 'allspice', 'baharat', 'sumac', 'coriander seed', 'curry powder', 'garam masala', 'powder', 'seasoning',
      'نمک', 'فلفل', 'ادویه', 'زردچوبه', 'دارچین', 'زعفران', '=هل', 'زیره', 'سماق', 'پاپریکا', 'جوز']),
  ('tomato', ['tomato', 'گوجه']),
  ('carrot', ['carrot', 'هویج']),
  ('cucumber', ['cucumber', 'zucchini', 'courgette', 'gherkin', 'pickle', 'خیار', 'کدو']),
  ('broccoli', ['broccoli', 'cauliflower', 'brussels sprout', 'کلم بروکلی', 'گل کلم', 'بروکلی']),
  ('leafy_green', ['spinach', 'lettuce', 'kale', 'cabbage', 'rocket', 'arugula', 'silverbeet', 'chard', 'greens',
      'اسفناج', 'کاهو', 'کلم', 'سبزی']),
  ('herb', ['parsley', 'coriander', 'cilantro', 'dill', 'mint', 'basil', 'thyme', 'rosemary', 'oregano', 'tarragon',
      'bay leaf', 'bay leaves', 'herb', 'chives', 'fenugreek',
      'جعفری', 'گشنیز', 'شوید', 'نعناع', 'نعنا', 'ریحان', 'آویشن', 'رزماری', 'ترخون', 'برگ بو', 'شنبلیله', 'مرزه', 'تره']),
  ('corn', ['corn', 'polenta', 'ذرت']),
  ('mushroom', ['mushroom', 'قارچ']),
  ('avocado', ['avocado', 'آووکادو', 'اووکادو', 'آوکادو']),
  ('olive', ['olive', 'زیتون']),
  ('pea', ['peas', 'pea', 'snow pea', 'edamame', 'نخود فرنگی', 'نخودفرنگی']),
  ('beans', ['bean', 'chickpea', 'lentil', 'split pea', 'لوبیا', 'نخود', 'عدس', 'لپه', 'ماش', 'باقلا']),
  ('lime', ['lime', 'لیمو عمانی', 'لیموعمانی']),
  ('lemon', ['lemon', 'لیمو', 'آبلیمو', 'آب لیمو']),
  ('banana', ['banana', 'موز']),
  ('strawberry', ['strawberry', 'strawberries', 'توت فرنگی', 'توت‌فرنگی']),
  ('blueberries', ['blueberry', 'blueberries', 'berry', 'berries', 'raspberry', 'raspberries', 'تمشک', 'توت']),
  ('grapes', ['grape', 'raisin', 'sultana', 'currant', 'انگور', 'کشمش', 'مویز']),
  ('cherries', ['cherry', 'cherries', 'barberry', 'barberries', 'cranberry', 'cranberries', 'گیلاس', 'آلبالو', 'زرشک']),
  ('watermelon', ['watermelon', 'هندوانه']),
  ('melon', ['melon', 'cantaloupe', 'rockmelon', 'honeydew', 'طالبی', 'خربزه']),
  ('peach', ['peach', 'apricot', 'nectarine', 'هلو', 'زردآلو', 'شلیل']),
  ('pear', ['pear', 'quince', 'گلابی']),
  ('kiwi', ['kiwi', 'کیوی']),
  ('mango', ['mango', 'انبه']),
  ('pineapple', ['pineapple', 'آناناس']),
  ('coconut', ['coconut', 'نارگیل']),
  ('orange', ['orange', 'mandarin', 'tangerine', 'clementine', 'پرتقال', 'نارنگی', 'نارنج']),
  ('chestnut', ['chestnut', 'شاه بلوط']),
  ('nuts', ['nut', 'almond', 'walnut', 'pistachio', 'cashew', 'hazelnut', 'pecan', 'peanut', 'pine nut', 'seed',
      'گردو', 'بادام', 'پسته', 'فندق', 'بادام زمینی', 'تخمه', 'کنجد']),
  ('cheese', ['cheese', 'feta', 'parmesan', 'mozzarella', 'cheddar', 'halloumi', 'ricotta', 'mascarpone', 'پنیر', 'کشک']),
  ('butter', ['butter', 'ghee', 'margarine', '=کره', 'روغن حیوانی']),
  ('milk', ['milk', 'cream', 'yoghurt', 'yogurt', 'buttermilk', 'kefir', '=شیر', 'خامه', 'ماست', 'دوغ']),
  ('croissant', ['croissant', 'pastry', 'puff', 'filo', 'phyllo', 'خمیر هزارلا', 'خمیر یوفکا']),
  ('baguette', ['baguette', 'breadcrumb', 'panko', 'پودر سوخاری', 'سوخاری']),
  ('flatbread', ['flatbread', 'tortilla', 'pita', 'lavash', 'wrap', 'naan', 'لواش', 'نان لواش', 'نان بربری', 'تافتون']),
  ('bread', ['bread', 'bun', 'roll', 'toast', 'brioche', '=نان', 'نون']),
  ('rice', ['rice', 'برنج', 'پلو']),
  ('pasta', ['pasta', 'spaghetti', 'noodle', 'macaroni', 'penne', 'fettuccine', 'lasagne', 'lasagna', 'vermicelli',
      'ماکارونی', 'پاستا', 'اسپاگتی', 'رشته', 'لازانیا']),
  ('grain', ['flour', 'wheat', 'oat', 'barley', 'bulgur', 'quinoa', 'semolina', 'couscous', 'cornflour', 'starch',
      '=آرد', 'گندم', '=جو', 'بلغور', 'سمولینا', 'نشاسته']),
  ('bacon', ['bacon', 'ham', 'prosciutto', 'pancetta', 'salami', 'sausage', 'chorizo', 'pepperoni', 'کالباس', 'سوسیس', 'ژامبون', 'بیکن']),
  ('lamb', ['lamb', 'mutton', 'goat', 'shank', 'ribs', 'گوسفند', '=بره', 'ماهیچه', 'دنده', 'گوساله']),
  ('squid', ['squid', 'calamari', 'octopus', 'ماهی مرکب', 'کالاماری']),
  ('shrimp', ['shrimp', 'prawn', 'میگو']),
  ('lobster', ['lobster', 'crayfish', 'لابستر']),
  ('crab', ['crab', 'خرچنگ']),
  ('fish', ['fish', 'salmon', 'tuna', 'cod', 'snapper', 'barramundi', 'trout', 'sardine', 'anchovy', 'anchovies',
      'ماهی', 'تن ماهی', 'قزل آلا', 'سالمون']),
  ('chicken', ['chicken', 'turkey', 'duck', 'poultry', 'drumstick', 'مرغ', 'جوجه', 'بوقلمون', 'اردک']),
  ('meat', ['beef', 'steak', 'mince', 'minced', 'ground meat', 'veal', 'pork', 'meat', 'brisket', 'گوشت', 'چرخ کرده', 'چرخ‌کرده', 'استیک']),
  ('honey', ['honey', 'molasses', 'treacle', 'maple', 'عسل', 'شیره']),
  ('cookie', ['biscuit', 'cookie', 'cracker', 'بیسکویت', 'کوکی']),
  ('coffee', ['coffee', 'espresso', 'قهوه']),
  ('tea', ['tea', '=چای']),
  ('wine', ['wine', 'sherry', 'brandy', 'rum', 'beer', 'شراب']),
  ('ice', ['ice', '=یخ']),
  ('water', ['water', 'oil', '=آب', 'روغن']),
];

const String _fallback = 'bowl';

String _normalise(String text) => text
    .toLowerCase()
    .replaceAll('ي', 'ی')
    .replaceAll('ك', 'ک')
    .replaceAll('\u200c', ' ');

final _persian = RegExp(r'[\u0600-\u06FF]');
final _separators = RegExp(r'[\s,.;:()\-–/]+');
final Map<String, RegExp> _englishWords = {};

bool _matches(String line, List<String> tokens, String word) {
  if (word.startsWith('=')) return tokens.contains(word.substring(1));
  final normalised = _normalise(word);
  if (_persian.hasMatch(normalised)) return line.contains(normalised);
  final pattern = _englishWords.putIfAbsent(normalised, () => RegExp('\\b${RegExp.escape(normalised)}(?:s|es)?\\b'));
  return pattern.hasMatch(line);
}

/// The asset name of the picture for an ingredient line, without the folder: "onion", "chicken", or "bowl".
String ingredientIconName(String text) {
  final line = _normalise(text);
  final tokens = line.split(_separators).where((t) => t.isNotEmpty).toList();
  for (final (icon, words) in _icons) {
    for (final word in words) {
      if (_matches(line, tokens, word)) return icon;
    }
  }
  return _fallback;
}

/// The picture to show in front of an ingredient line. [others] is the same food in other words, for a line in a language the
/// pictures don't know.
String ingredientIcon(String text, [List<String> others = const []]) {
  final name = [text, ...others].map(ingredientIconName).firstWhere((name) => name != _fallback, orElse: () => _fallback);
  return 'assets/ingredients/$name.png';
}
