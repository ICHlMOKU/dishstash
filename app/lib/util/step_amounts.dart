/// Amounts written inside a recipe's steps ("Brown 5 pounds of ground beef", "۵۰۰ گرم گوشت را تفت دهید") follow
/// the servings and the units the cook picked, the same way the ingredient list does, and so do oven
/// temperatures. Only weights and volumes change: "cut into 4 pieces" and "cook for 10 minutes" stay as written.
library;

import 'eastern_amounts.dart';
import 'ingredients.dart';
import 'units.dart';

const _fractions = '½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞';

// "1,500", "1 1/2", "1/2", "1½", "2.5", "2,5", "½"
const _number = '(?:\\d{1,3}(?:,\\d{3})+(?!\\d)|\\d+\\s+\\d+/\\d+|\\d+/\\d+|\\d+(?:[.,]\\d+)?\\s*[$_fractions]'
    '|\\d+(?:[.,]\\d+)?|[$_fractions])';

// Words that end what an amount is of: "2 cups of flour into the bowl" is about "of flour".
const _stopWords = 'and|then|until|with|into|in|to|for|or|plus|over|on|at|so|while|before|after|from|onto|each';

/// An amount and its unit in a sentence, then up to four words saying what it is (they pick grams or millilitres
/// for a cup of something): "5 pounds of ground beef", "1-2 tbsp olive oil", "a 14-oz can".
final _westernAmount = RegExp(
  '(?<![\\w.,/$_fractions])($_number)(?:(\\s*(?:-|–|—|to)\\s*)($_number))?(\\s*-\\s*|\\s*)'
  '(fl\\.?\\s*oz|${measureWords.map(RegExp.escape).join('|')})(\\.?)(?![A-Za-z])'
  '((?:[ \\t]+(?!(?:$_stopWords)\\b)[^\\s\\d,.;:!?()\\[\\]،؛]+){0,4})',
  caseSensitive: false,
);

const _easternNumber = '[0-9۰-۹٠-٩]+(?:[.,٫/][0-9۰-۹٠-٩]+)?';

/// The same in Persian and Arabic: "۵۰۰ گرم گوشت چرخ‌کرده", "۲ تا ۳ قاشق غذاخوری روغن".
final _easternAmount = RegExp(
  '(?<![0-9۰-۹٠-٩.,٫/])($_easternNumber)(?:(\\s*(?:-|–|تا|الی|إلى)\\s*)($_easternNumber))?(\\s*)'
  '($easternMeasurePattern)(?=[\\s،,.:;)!?؟]|\$)((?:\\s+[^\\s0-9۰-۹٠-٩،,.:;!?؟()]+){0,3})',
);

final _thousands = RegExp(r',(?=\d{3}(?!\d))');

/// A step's text with its amounts multiplied by [factor] and, unless [units] is [Units.asWritten], in metric or
/// US measures, and its oven temperatures in °C or °F.
String showStep(String text, {double factor = 1, Units units = Units.asWritten}) {
  final scaled = (factor - 1).abs() >= 0.0001;
  if (!scaled && units == Units.asWritten) return text;
  final western = text.replaceAllMapped(_westernAmount, (match) => _western(match, factor, units));
  final eastern = western.replaceAllMapped(
    _easternAmount,
    (match) => showIngredient(match.group(0)!, factor: factor, units: units),
  );
  return showTemperatures(eastern, units);
}

String _western(Match match, double factor, Units units) {
  final low = match.group(1)!.replaceAll(_thousands, '');
  final rangeSep = match.group(2) ?? '';
  final high = (match.group(3) ?? '').replaceAll(_thousands, '');
  final gap = match.group(4)!;
  final unitText = match.group(5)!;
  final dot = match.group(6)!;
  final words = match.group(7)!;
  final amount = '$low$rangeSep$high';
  if (gap.contains('-')) return _joined(match, amount, unitText, dot, words, factor, units);
  final snippet = '$amount$gap$unitText$dot$words';
  final shown = showIngredient(snippet, factor: factor, units: units);
  return shown == snippet ? match.group(0)! : shown;
}

/// "a 5-pound roast": the amount describes the thing, so a scaled one stays joined to it ("a 10-pound roast");
/// one in other measures is written the usual way ("a 4.5 kg roast").
String _joined(Match match, String amount, String unitText, String dot, String words, double factor, Units units) {
  final plain = '$amount $unitText';
  final converted = showIngredient(plain, factor: factor, units: units);
  if (converted != scaleIngredient(plain, factor)) return '$converted$words';
  if ((factor - 1).abs() < 0.0001) return match.group(0)!;
  final read = readAmount(plain);
  if (read == null) return match.group(0)!;
  final rangeSep = match.group(2) ?? '';
  var number = formatAmount(read.low * factor, read.unit);
  if (read.high != null) number = '$number$rangeSep${formatAmount(read.high! * factor, read.unit)}';
  return '$number${match.group(4)}$unitText$dot$words';
}
