/// Scales the amount at the start of an ingredient line, e.g. "1 1/2 cups flour" × 2 → "3 cups flour".
/// Mirrors the server's ingredients.py so the app and the grocery list agree.
library;

import 'eastern_amounts.dart';

const _fractionGlyphs = {
  '½': [1, 2],
  '⅓': [1, 3],
  '⅔': [2, 3],
  '¼': [1, 4],
  '¾': [3, 4],
  '⅕': [1, 5],
  '⅖': [2, 5],
  '⅗': [3, 5],
  '⅘': [4, 5],
  '⅙': [1, 6],
  '⅚': [5, 6],
  '⅛': [1, 8],
  '⅜': [3, 8],
  '⅝': [5, 8],
  '⅞': [7, 8],
};

const _metric = {'g', 'kg', 'mg', 'ml', 'l', 'cm'};

const _unitWords = <String, String>{
  'teaspoons': 'tsp', 'teaspoon': 'tsp', 'tsps': 'tsp', 'tsp': 'tsp',
  'tablespoons': 'tbsp', 'tablespoon': 'tbsp', 'tbsps': 'tbsp', 'tbsp': 'tbsp', 'tbs': 'tbsp',
  'cups': 'cup', 'cup': 'cup',
  'grams': 'g', 'gram': 'g', 'gr': 'g', 'g': 'g',
  'kilograms': 'kg', 'kilogram': 'kg', 'kilos': 'kg', 'kilo': 'kg', 'kgs': 'kg', 'kg': 'kg',
  'milligrams': 'mg', 'mg': 'mg',
  'millilitres': 'ml', 'milliliters': 'ml', 'millilitre': 'ml', 'milliliter': 'ml', 'mls': 'ml', 'ml': 'ml',
  'litres': 'l', 'liters': 'l', 'litre': 'l', 'liter': 'l', 'l': 'l',
  'ounces': 'oz', 'ounce': 'oz', 'oz': 'oz',
  'pounds': 'lb', 'pound': 'lb', 'lbs': 'lb', 'lb': 'lb',
  'cloves': 'clove', 'clove': 'clove',
  'cans': 'can', 'can': 'can', 'tins': 'can', 'tin': 'can',
  'pinches': 'pinch', 'pinch': 'pinch',
  'slices': 'slice', 'slice': 'slice',
  'bunches': 'bunch', 'bunch': 'bunch',
  'handfuls': 'handful', 'handful': 'handful',
  'sticks': 'stick', 'stick': 'stick',
  'sprigs': 'sprig', 'sprig': 'sprig',
  'pieces': 'piece', 'piece': 'piece',
  'packets': 'packet', 'packet': 'packet', 'packs': 'packet', 'pack': 'packet',
  'jars': 'jar', 'jar': 'jar',
  'heads': 'head', 'head': 'head',
  'dashes': 'dash', 'dash': 'dash',
  'blocks': 'block', 'block': 'block',
  'bags': 'bag', 'bag': 'bag',
  'bottles': 'bottle', 'bottle': 'bottle',
  'boxes': 'box', 'box': 'box',
  'tubs': 'tub', 'tub': 'tub',
  'cartons': 'carton', 'carton': 'carton',
  'pouches': 'pouch', 'pouch': 'pouch',
  'containers': 'container', 'container': 'container',
  'loaves': 'loaf', 'loaf': 'loaf',
  'ears': 'ear', 'ear': 'ear',
  'splashes': 'splash', 'splash': 'splash',
  'drops': 'drop', 'drop': 'drop',
  'sheets': 'sheet', 'sheet': 'sheet',
  'stalks': 'stalk', 'stalk': 'stalk',
  'scoops': 'scoop', 'scoop': 'scoop',
  'knobs': 'knob', 'knob': 'knob',
  // single-word units in Spanish, Portuguese, French, Italian and German
  'cucharadas': 'tbsp', 'cucharada': 'tbsp', 'cdas': 'tbsp', 'cda': 'tbsp', 'cucchiai': 'tbsp', 'cucchiaio': 'tbsp',
  'cucharaditas': 'tsp', 'cucharadita': 'tsp', 'cdtas': 'tsp', 'cdta': 'tsp', 'cucchiaini': 'tsp', 'cucchiaino': 'tsp',
  'tazas': 'cup', 'taza': 'cup', 'tasses': 'cup', 'tasse': 'cup', 'tassen': 'cup', 'tazze': 'cup', 'tazza': 'cup',
  'gramos': 'g', 'gramo': 'g', 'grammes': 'g', 'gramme': 'g', 'gramm': 'g', 'grammi': 'g', 'grammo': 'g', 'gramas': 'g',
  'litros': 'l', 'litro': 'l', 'litri': 'l',
  'pizcas': 'pinch', 'pizca': 'pinch', 'prise': 'pinch', 'pizzico': 'pinch', 'pitada': 'pinch',
  'dientes': 'clove', 'diente': 'clove', 'gousses': 'clove', 'gousse': 'clove', 'spicchi': 'clove', 'spicchio': 'clove',
  'zehen': 'clove', 'zehe': 'clove', 'dentes': 'clove',
  // German: the short ones are written in capitals, "el" is also Spanish for "the"
  'EL': 'tbsp', 'TL': 'tsp', 'esslöffel': 'tbsp', 'teelöffel': 'tsp', 'prisen': 'pinch', 'dosen': 'can', 'becher': 'tub',
  'packungen': 'packet', 'packung': 'packet', 'päckchen': 'packet', 'bund': 'bunch', 'scheiben': 'slice', 'scheibe': 'slice', 'stück': 'piece',
  'latas': 'can', 'lata': 'can', 'dose': 'can',
  'pints': 'pint', 'pint': 'pint', 'pt': 'pint',
  'quarts': 'quart', 'quart': 'quart', 'qt': 'quart',
  'gallons': 'gallon', 'gallon': 'gallon', 'gal': 'gallon',
  'cm': 'cm',
};

/// Unit words written out in full, singular and plural, so a scaled amount reads right: "1 pound" × 2 is
/// "2 pounds", "2 cups" × ½ is "1 cup". Short forms ("lb", "tbsp", "g") stay as they are.
const _plural = {
  'cup': 'cups',
  'clove': 'cloves',
  'can': 'cans',
  'pinch': 'pinches',
  'slice': 'slices',
  'bunch': 'bunches',
  'handful': 'handfuls',
  'stick': 'sticks',
  'sprig': 'sprigs',
  'piece': 'pieces',
  'packet': 'packets',
  'jar': 'jars',
  'head': 'heads',
  'dash': 'dashes',
  'block': 'blocks',
  'bag': 'bags',
  'bottle': 'bottles',
  'box': 'boxes',
  'tub': 'tubs',
  'carton': 'cartons',
  'pouch': 'pouches',
  'container': 'containers',
  'loaf': 'loaves',
  'ear': 'ears',
  'splash': 'splashes',
  'drop': 'drops',
  'sheet': 'sheets',
  'stalk': 'stalks',
  'scoop': 'scoops',
  'knob': 'knobs',
  'pint': 'pints',
  'quart': 'quarts',
  'gallon': 'gallons',
  'pound': 'pounds',
  'ounce': 'ounces',
  'tablespoon': 'tablespoons',
  'teaspoon': 'teaspoons',
  'gram': 'grams',
  'kilogram': 'kilograms',
  'kilo': 'kilos',
  'litre': 'litres',
  'liter': 'liters',
  'millilitre': 'millilitres',
  'milliliter': 'milliliters',
};
final _singular = {for (final entry in _plural.entries) entry.value: entry.key};

/// Weights and volumes, the units an amount inside a step can have: not pieces, cloves or cans, whose numbers
/// in a sentence ("cut into 4 pieces") aren't amounts to change.
const _measures = {'tsp', 'tbsp', 'cup', 'g', 'kg', 'mg', 'ml', 'l', 'oz', 'lb', 'pint', 'quart', 'gallon', 'stick'};

/// Every word for a weight or volume ("pounds", "tbsp", "grams", "tazas"), longest first.
final List<String> measureWords = _unitWords.entries.where((e) => _measures.contains(e.value)).map((e) => e.key).toList()
  ..sort((a, b) => b.length.compareTo(a.length));

const _number = r'(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?\s*[½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞]|\d+(?:[.,]\d+)?|[½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞])';
final _qty = RegExp('^\\s*($_number)(?:\\s*(?:-|–|—|to|or)\\s*($_number))?', caseSensitive: false);
final _unitRe = RegExp(r'^\s*([A-Za-zÀ-ÖØ-öø-ÿ]+)\.?(?=\s|$|\)|,)');
final _connector = RegExp(r"^(?:of|de la|de los|de las|del|de|du|des|di|da|do)\s+|^d['’]", caseSensitive: false);
final _flOz = RegExp(r'^\s*(fl\.?\s*oz)\.?(?=\s|$|\)|,)', caseSensitive: false);

/// The unit right at the start of [text]: its short form ("cup", "g", "floz"), the words as written and where
/// they end. Null when [text] doesn't start with a unit this file knows.
(String, String, int)? _unitAt(String text) {
  final fl = _flOz.firstMatch(text);
  if (fl != null) return ('floz', fl.group(1)!, fl.end);
  final match = _unitRe.firstMatch(text);
  if (match == null) return null;
  final word = match.group(1) ?? '';
  final known = _unitWords[word] ?? _unitWords[word.toLowerCase()];
  return known == null ? null : (known, word, match.end);
}

/// The amount at the start of an ingredient line, read as numbers: "1-2 cups flour" → 1, 2, "cup", " flour".
class LeadingAmount {
  const LeadingAmount(this.leading, this.low, this.high, this.unit, this.rest);

  /// Spaces before the amount.
  final String leading;
  final double low;

  /// The top of a range ("1-2 cups"), or null.
  final double? high;

  /// The unit's short form ("cup", "g", "tbsp", "floz"), or null when there is none or it isn't known.
  final String? unit;

  /// Everything after the amount and its unit: " plain flour".
  final String rest;
}

/// Reads the amount at the start of an ingredient line; null when the line doesn't start with one.
LeadingAmount? readAmount(String text) {
  final match = _qty.firstMatch(text);
  if (match == null) return null;
  final low = parseNumber(match.group(1) ?? '');
  if (low == null) return null;
  final high = match.group(2) != null ? parseNumber(match.group(2)!) : null;
  final after = text.substring(match.end);
  final unit = _unitAt(after);
  final leading = text.substring(0, text.length - text.trimLeft().length);
  return LeadingAmount(leading, low, high, unit?.$1, unit == null ? after : after.substring(unit.$3));
}

double? parseNumber(String raw) {
  var text = raw.trim();
  if (text.isEmpty) return null;
  var total = 0.0;
  var found = false;
  _fractionGlyphs.forEach((glyph, parts) {
    if (text.contains(glyph)) {
      total += parts[0] / parts[1];
      text = text.replaceAll(glyph, ' ');
      found = true;
    }
  });
  for (final part in text.split(RegExp(r'\s+')).where((p) => p.isNotEmpty)) {
    final cleaned = part.replaceAll(',', '.');
    if (cleaned.contains('/')) {
      final pieces = cleaned.split('/');
      final top = double.tryParse(pieces[0]);
      final bottom = double.tryParse(pieces.length > 1 ? pieces[1] : '');
      if (top == null || bottom == null || bottom == 0) return null;
      total += top / bottom;
    } else {
      final value = double.tryParse(cleaned);
      if (value == null) return null;
      total += value;
    }
    found = true;
  }
  return found ? total : null;
}

String _trim(double value, int places) {
  var text = value.toStringAsFixed(places);
  if (text.contains('.')) {
    text = text.replaceFirst(RegExp(r'0+$'), '');
    text = text.replaceFirst(RegExp(r'\.$'), '');
  }
  return text.isEmpty ? '0' : text;
}

String formatAmount(double value, String? unit) {
  if (value <= 0) return '0';
  if (unit != null && _metric.contains(unit)) {
    if (unit == 'g' || unit == 'ml' || unit == 'mg') {
      return value >= 10 ? value.round().toString() : _trim(value, 1);
    }
    return _trim(value, 2);
  }
  var whole = value.floor();
  final rest = value - whole;
  // [numerator, denominator] of the fractions a cook would write, with their glyphs below
  const nice = [
    [0, 1], [1, 8], [1, 4], [1, 3], [3, 8], [1, 2], [5, 8], [2, 3], [3, 4], [7, 8], [1, 1],
  ];
  const glyphs = ['', '⅛', '¼', '⅓', '⅜', '½', '⅝', '⅔', '¾', '⅞', ''];
  var best = 0;
  for (var i = 0; i < nice.length; i++) {
    final candidate = nice[i][0] / nice[i][1];
    final current = nice[best][0] / nice[best][1];
    if ((candidate - rest).abs() < (current - rest).abs()) best = i;
  }
  final closest = nice[best][0] / nice[best][1];
  if ((closest - rest).abs() > 1 / 16 && whole < 10) return _trim(value, 2);
  if (best == nice.length - 1) {
    whole += 1;
    best = 0;
  }
  if (whole >= 10 && best != 0 && best != 5) return value.round().toString();
  if (best == 0) return '$whole';
  final glyph = glyphs[best];
  return whole == 0 ? glyph : '$whole$glyph';
}

/// Returns the ingredient line with its leading amount multiplied by [factor].
String scaleIngredient(String text, double factor) {
  if ((factor - 1).abs() < 0.0001) return text;
  // "۸۰۰ گرم گوشت گوساله", "کره ۲۰ گرم": Persian and Arabic lines, in their own digits and words
  final eastern = readEasternAmount(text);
  if (eastern != null) return scaleEastern(eastern, factor);
  final match = _qty.firstMatch(text);
  if (match == null) return text;
  final low = parseNumber(match.group(1) ?? '');
  if (low == null) return text;
  final high = match.group(2) != null ? parseNumber(match.group(2)!) : null;
  var rest = text.substring(match.end);
  final found = _unitAt(rest);
  final unit = found?.$1;
  final unitText = found?.$2 ?? '';
  var amount = formatAmount(low * factor, unit);
  if (high != null) amount = '$amount–${formatAmount(high * factor, unit)}';
  if (unit != null && unitText.isNotEmpty) {
    final newQty = (high ?? low) * factor;
    final lower = unitText.toLowerCase();
    final word = newQty > 1 ? _plural[lower] : _singular[lower];
    if (word != null) rest = rest.replaceFirst(unitText, _sameCase(word, unitText));
  }
  final leading = text.substring(0, text.length - text.trimLeft().length);
  return '$leading$amount$rest';
}

/// [word] with a capital first letter when [like] has one: "Cups" stays "Cup", not "cup".
String _sameCase(String word, String like) =>
    like[0] != like[0].toLowerCase() ? word[0].toUpperCase() + word.substring(1) : word;

/// What food is bought in. After a weight it still belongs to the amount: "340 g bag frozen spinach", "1 (8 oz) block feta".
const _packs = 'bags?|blocks?|bottles?|boxes|box|cans?|cartons?|containers?|jars?|packages?|packets?|packs?|pouches|pouch|tins?|tubs?';
final _pack = RegExp('^\\s*(?:$_packs)(?=\\s+[^\\s,(])', caseSensitive: false);
final _sizedPack = RegExp('^\\s*\\(?\\s*\\d+(?:[.,]\\d+)?\\s*-?\\s*(?:g|kg|ml|l|oz|ounces?|lb|pounds?)\\.?\\s*\\)?\\s+(?:$_packs)(?=\\s+[^\\s,(])', caseSensitive: false);
const _weights = {'g', 'kg', 'ml', 'l', 'oz', 'floz', 'lb'};

/// Splits an ingredient line into its amount and what it is, for the amount column:
/// "800g chicken breast, cubed" → ("800g", "chicken breast, cubed"), "2 cups of flour" → ("2 cups", "flour").
/// A line that doesn't start with an amount comes back whole, with an empty amount.
(String, String) splitAmount(String text) {
  final match = _qty.firstMatch(text);
  if (match == null) return ('', text.trim());
  var end = match.end;
  final unit = _unitAt(text.substring(end));
  if (unit != null) end += unit.$3;
  final pack = unit == null
      ? _sizedPack.firstMatch(text.substring(end))
      : _weights.contains(unit.$1)
      ? _pack.firstMatch(text.substring(end))
      : null;
  if (pack != null) end += pack.end;
  // "2 cups of flour", "2 tazas de harina", "250 g de farine", "3 spicchi d'aglio", "200 g di spaghetti"
  var name = text.substring(end).trim().replaceFirst(_connector, '').trim();
  if (name.isEmpty) return ('', text.trim());
  return (text.substring(0, end).trim(), name);
}
