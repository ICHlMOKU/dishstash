/// Amounts in Persian and Arabic ingredient lines: Persian (۰-۹) or Arabic (٠-٩) digits, the amount first
/// ("۸۰۰ گرم گوشت گوساله", as the AI writes it) or last ("کره ۲۰ گرم", as captions do), and units written in
/// Persian or Arabic (پیمانه, قاشق غذاخوری, ق‌غ, گرم, كوب…). Numbers are written back in the line's own digits.
library;

import 'ingredients.dart';

/// Persian and Arabic unit words, and the short form the rest of the app uses.
const _units = <String, String>{
  'قاشق غذاخوری': 'tbsp', 'قاشق غذا خوری': 'tbsp', 'قاشق‌غذاخوری': 'tbsp', 'ق‌غ': 'tbsp', 'ق غ': 'tbsp', 'قغ': 'tbsp',
  'قاشق چای‌خوری': 'tsp', 'قاشق چایخوری': 'tsp', 'قاشق چای خوری': 'tsp', 'ق‌چ': 'tsp', 'ق چ': 'tsp', 'قچ': 'tsp',
  'پیمانه': 'cup', 'لیوان': 'cup', 'فنجان': 'cup', 'فنجون': 'cup',
  'کیلوگرم': 'kg', 'کیلو': 'kg', 'گرم': 'g',
  'میلی‌لیتر': 'ml', 'میلی لیتر': 'ml', 'میلیلیتر': 'ml', 'سی‌سی': 'ml', 'سی سی': 'ml', 'لیتر': 'l',
  'حبه': 'clove', 'عدد': 'piece', 'بسته': 'packet', 'تکه': 'piece',
  'ملعقة كبيرة': 'tbsp', 'ملاعق كبيرة': 'tbsp', 'ملعقة صغيرة': 'tsp', 'ملاعق صغيرة': 'tsp',
  'أكواب': 'cup', 'كوب': 'cup', 'كيلوغرام': 'kg', 'كيلو': 'kg', 'غرام': 'g', 'جرام': 'g',
  'مل': 'ml', 'لتر': 'l', 'فص': 'clove', 'حبات': 'piece', 'حبة': 'piece',
};

const _persianWords = <String, String>{
  'g': 'گرم', 'kg': 'کیلوگرم', 'ml': 'میلی‌لیتر', 'l': 'لیتر', 'oz': 'اونس', 'lb': 'پوند',
  'cup': 'پیمانه', 'tbsp': 'قاشق غذاخوری', 'tsp': 'قاشق چای‌خوری',
};
const _arabicWords = <String, String>{
  'g': 'غرام', 'kg': 'كيلوغرام', 'ml': 'مل', 'l': 'لتر', 'oz': 'أونصة', 'lb': 'رطل',
  'cup': 'كوب', 'tbsp': 'ملعقة كبيرة', 'tsp': 'ملعقة صغيرة',
};

const _persianDigits = '۰۱۲۳۴۵۶۷۸۹';
const _arabicDigits = '٠١٢٣٤٥٦٧٨٩';
const _westernDigits = '0123456789';

final _arabicScript = RegExp(r'[\u0600-\u06FF]');
// Letters only Persian has (پ چ ژ گ ک ی): Persian words for a converted unit, else Arabic ones
final _persianLetters = RegExp(r'[پچژگکی]');
final _anyDigit = RegExp(r'[0-9۰-۹٠-٩]');

const _num = r'[0-9۰-۹٠-٩]+(?:[.,٫/][0-9۰-۹٠-٩]+)?';
const _rangeSep = r'\s*(?:-|–|تا|الی|إلى)\s*';
final _unitPattern = (_units.keys.toList()..sort((a, b) => b.length.compareTo(a.length))).map(RegExp.escape).join('|');

/// The Persian and Arabic words for weights and volumes (not cloves or pieces), longest first, as a pattern.
final String easternMeasurePattern = (_units.entries
        .where((e) => const {'tbsp', 'tsp', 'cup', 'kg', 'g', 'ml', 'l'}.contains(e.value))
        .map((e) => e.key)
        .toList()
      ..sort((a, b) => b.length.compareTo(a.length)))
    .map(RegExp.escape)
    .join('|');

// "۸۰۰ گرم گوشت گوساله", "۲۰ تا ۳۰ گرم شکر", "۳۵۰گرم چرخ کرده", "۲ تکه سینه مرغ"
final _amountFirst = RegExp(
  '^(\\s*)($_num)(?:($_rangeSep)($_num))?(\\s*)($_unitPattern)?((?=[\\s،,.:;)+]|\$).*)\$',
);
// "کره ۲۰ گرم", "پیاز نگینی ۲.۵ پیمانه", "پاپریکا: ۱ قاشق چای‌خوری"
final _amountLast = RegExp(
  '^(.*?[^\\s0-9۰-۹٠-٩.,٫/])(\\s*)($_num)(?:($_rangeSep)($_num))?(\\s*)($_unitPattern)?(\\s*)\$',
);

/// One Persian or Arabic line split around its amount, so the amount can be changed and the rest kept.
class EasternAmount {
  EasternAmount._(this.original, this.before, this.low, this.high, this.rangeSep, this.gap, this.unit, this.unitText,
      this.after, this.digits, this.amountFirst, this.persian);

  /// The line as written.
  final String original;

  /// The text before the number (spaces, or the name when the amount comes last).
  final String before;
  final double low;
  final double? high;

  /// As written between the two numbers of a range ("-", " تا ").
  final String rangeSep;

  /// As written between the number and the unit.
  final String gap;

  /// The unit's short form ("g", "cup", "tbsp"), or null.
  final String? unit;
  final String unitText;

  /// The text after the unit (the name when the amount comes first).
  final String after;

  /// The digits the line uses, written back the same way.
  final String digits;
  final bool amountFirst;
  final bool persian;

  /// What the line is about: "گوشت گوساله".
  String get name => (amountFirst ? after : before).trim().replaceFirst(RegExp(r'[:：]$'), '').trim();

  /// The unit in this line's language: Persian or Arabic words for "g", "cup", "tbsp"…
  String unitWords(String unit) => (persian ? _persianWords : _arabicWords)[unit] ?? unit;

  /// The line with new numbers (in western digits) and unit words in place of the old ones.
  String rebuild(String lowText, String? highText, String units) {
    final number = writeDigits(lowText, digits) + (highText == null ? '' : rangeSep + writeDigits(highText, digits));
    final unitPart = units.isEmpty ? '' : '${gap.isEmpty ? ' ' : gap}$units';
    return '$before$number$unitPart$after';
  }
}

/// [text] with Persian and Arabic digits (and the Persian decimal sign) as western ones.
String toWestern(String text) {
  final out = StringBuffer();
  for (final rune in text.runes) {
    final char = String.fromCharCode(rune);
    final persian = _persianDigits.indexOf(char);
    final arabic = _arabicDigits.indexOf(char);
    if (persian >= 0) {
      out.write(persian);
    } else if (arabic >= 0) {
      out.write(arabic);
    } else if (char == '٫') {
      out.write('.');
    } else {
      out.write(char);
    }
  }
  return out.toString();
}

/// [western] ("2.5") written with [digits] ("۲.۵").
String writeDigits(String western, String digits) {
  if (digits == _westernDigits) return western;
  return western.split('').map((c) {
    final i = _westernDigits.indexOf(c);
    return i >= 0 ? digits[i] : c;
  }).join();
}

/// The digits [number] is written in: Persian, Arabic or western.
String digitsOf(String number) {
  if (number.contains(RegExp(r'[۰-۹]'))) return _persianDigits;
  if (number.contains(RegExp(r'[٠-٩]'))) return _arabicDigits;
  return _westernDigits;
}

/// Reads the amount in a Persian or Arabic ingredient line; null for other lines and lines without one.
/// A line with more than one amount ("پاپریکا ۱ ق‌چ + نمک ۱ ق‌چ") is left alone: changing one would be wrong.
EasternAmount? readEasternAmount(String text) {
  if (!_arabicScript.hasMatch(text)) return null;
  final persian = _persianLetters.hasMatch(text);
  final first = _amountFirst.firstMatch(text);
  if (first != null) {
    final low = parseNumber(toWestern(first.group(2)!));
    if (low == null) return null;
    final high = first.group(4) == null ? null : parseNumber(toWestern(first.group(4)!));
    final unitText = first.group(6) ?? '';
    return EasternAmount._(text, first.group(1)!, low, high, first.group(3) ?? '', first.group(5) ?? '', _units[unitText],
        unitText, first.group(7)!, digitsOf(first.group(2)!), true, persian);
  }
  final last = _amountLast.firstMatch(text);
  if (last == null || _anyDigit.hasMatch(last.group(1)!)) return null;
  final low = parseNumber(toWestern(last.group(3)!));
  if (low == null) return null;
  final high = last.group(5) == null ? null : parseNumber(toWestern(last.group(5)!));
  final unitText = last.group(7) ?? '';
  return EasternAmount._(text, '${last.group(1)}${last.group(2)}', low, high, last.group(4) ?? '', last.group(6) ?? '',
      _units[unitText], unitText, last.group(8)!, digitsOf(last.group(3)!), false, persian);
}

String _trim(double value, int places) {
  var text = value.toStringAsFixed(places);
  if (text.contains('.')) {
    text = text.replaceFirst(RegExp(r'0+$'), '').replaceFirst(RegExp(r'\.$'), '');
  }
  return text;
}

/// A scaled number the way Persian recipes write it: whole grams and millilitres, otherwise up to two decimals.
String easternNumber(double value, String? unit) {
  if ((unit == 'g' || unit == 'ml') && value >= 10) return value.round().toString();
  return _trim(value, value < 10 ? 2 : 1);
}

/// The line with its amount multiplied by [factor], in its own digits and words.
String scaleEastern(EasternAmount amount, double factor) {
  if ((factor - 1).abs() < 0.0001) return amount.original;
  final high = amount.high;
  return amount.rebuild(easternNumber(amount.low * factor, amount.unit),
      high == null ? null : easternNumber(high * factor, amount.unit), amount.unitText);
}
