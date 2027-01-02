/// Shows a recipe's amounts in the measures the cook uses: as the recipe wrote them, metric (g, kg, ml, L, °C) or
/// US (oz, lb, cups, tbsp, tsp, °F). Only the display changes; the recipe on the server keeps its own words.
library;

import 'eastern_amounts.dart';
import 'ingredients.dart';

enum Units {
  asWritten('As written', 'Amounts stay the way the recipe wrote them'),
  metric('Metric', 'Grams, kilograms, millilitres and litres, °C'),
  us('US', 'Ounces and pounds, °F');

  const Units(this.label, this.detail);

  final String label;
  final String detail;

  static Units fromName(String? name) => Units.values.firstWhere((u) => u.name == name, orElse: () => Units.asWritten);
}

const _gramsPer = {'g': 1.0, 'kg': 1000.0, 'mg': 0.001, 'oz': 28.3495, 'lb': 453.592};
const _mlPer = {
  'ml': 1.0,
  'l': 1000.0,
  'tsp': 4.92892,
  'tbsp': 14.7868,
  'cup': 236.588,
  'floz': 29.5735,
  'pint': 473.176,
  'quart': 946.353,
  'gallon': 3785.41,
};
const _metricUnits = {'g', 'kg', 'mg', 'ml', 'l'};
const _gramsPerStickOfButter = 113.4;

/// How much a millilitre of an ingredient weighs, and whether it is poured (shown in ml) or weighed (in g).
class _Food {
  const _Food(this.gramsPerMl, {this.liquid = false});

  final double gramsPerMl;
  final bool liquid;
}

/// Common ingredients measured by the cup or spoon, most specific names first ("brown sugar" before "sugar").
/// Weights from the usual baking charts (a cup of plain flour 125 g, of sugar 200 g, of butter 227 g), rounded.
const _foods = <(String, _Food)>[
  ('coconut milk', _Food(0.97, liquid: true)),
  ('coconut cream', _Food(0.97, liquid: true)),
  ('buttermilk', _Food(1.03, liquid: true)),
  ('evaporated milk', _Food(1.07, liquid: true)),
  ('condensed milk', _Food(1.3, liquid: true)),
  ('chocolate chip', _Food(0.72)),
  ('chocolate', _Food(0.72)),
  ('milk', _Food(1.03, liquid: true)),
  ('cream cheese', _Food(0.98)),
  ('sour cream', _Food(0.97)),
  ('ice cream', _Food(0.55)),
  ('cream', _Food(1.0, liquid: true)),
  ('water', _Food(1.0, liquid: true)),
  ('stock', _Food(1.0, liquid: true)),
  ('broth', _Food(1.0, liquid: true)),
  ('juice', _Food(1.03, liquid: true)),
  ('vinegar', _Food(1.01, liquid: true)),
  ('oil', _Food(0.92, liquid: true)),
  ('soy sauce', _Food(1.15, liquid: true)),
  ('fish sauce', _Food(1.2, liquid: true)),
  ('worcestershire', _Food(1.1, liquid: true)),
  ('wine', _Food(0.99, liquid: true)),
  ('vanilla', _Food(0.88, liquid: true)),
  ('maple syrup', _Food(1.32, liquid: true)),
  ('syrup', _Food(1.33, liquid: true)),
  ('instant espresso', _Food(0.36)),
  ('instant coffee', _Food(0.36)),
  ('espresso powder', _Food(0.36)),
  ('coffee granule', _Food(0.36)),
  ('coffee', _Food(1.0, liquid: true)),
  ('espresso', _Food(1.0, liquid: true)),
  ('cocoa', _Food(0.36)),
  ('almond flour', _Food(0.41)),
  ('almond meal', _Food(0.41)),
  ('coconut flour', _Food(0.48)),
  ('cornflour', _Food(0.54)),
  ('cornstarch', _Food(0.54)),
  ('corn starch', _Food(0.54)),
  ('flour', _Food(0.53)),
  ('brown sugar', _Food(0.9)),
  ('powdered sugar', _Food(0.51)),
  ('icing sugar', _Food(0.51)),
  ('confectioners', _Food(0.51)),
  ('sugar', _Food(0.85)),
  ('peanut butter', _Food(1.09)),
  ('butter', _Food(0.96)),
  ('ghee', _Food(0.9)),
  ('margarine', _Food(0.96)),
  ('honey', _Food(1.42)),
  ('yoghurt', _Food(1.04)),
  ('yogurt', _Food(1.04)),
  ('mayonnaise', _Food(0.93)),
  ('mayo', _Food(0.93)),
  ('tahini', _Food(1.0)),
  ('tomato paste', _Food(1.1)),
  ('baking powder', _Food(0.81)),
  ('baking soda', _Food(0.97)),
  ('bicarbonate', _Food(0.97)),
  ('bicarb', _Food(0.97)),
  ('yeast', _Food(0.65)),
  // mixes: a packet of ranch or taco seasoning is 28 g in three spoons, and dried herbs weigh next to nothing
  ('italian seasoning', _Food(0.2)),
  ('mixed herbs', _Food(0.2)),
  ('seasoning', _Food(0.6)),
  ('garam masala', _Food(0.45)),
  ('baharat', _Food(0.45)),
  ('allspice', _Food(0.4)),
  ('cayenne', _Food(0.36)),
  ('dijon', _Food(1.05)),
  ('ketchup', _Food(1.1)),
  ('gochujang', _Food(1.2)),
  ('protein powder', _Food(0.35)),
  ('kosher salt', _Food(0.6)),
  ('salt', _Food(1.22)),
  ('rice', _Food(0.78)),
  ('oat', _Food(0.38)),
  ('quinoa', _Food(0.72)),
  ('lentil', _Food(0.81)),
  ('couscous', _Food(0.73)),
  ('panko', _Food(0.21)),
  ('breadcrumb', _Food(0.46)),
  ('bread crumb', _Food(0.46)),
  ('parmesan', _Food(0.42)),
  ('cheese', _Food(0.48)),
  ('raisin', _Food(0.61)),
  ('coconut', _Food(0.36)),
  ('walnut', _Food(0.5)),
  ('almond', _Food(0.6)),
  ('pecan', _Food(0.42)),
  ('cashew', _Food(0.58)),
  ('pistachio', _Food(0.52)),
  ('nut', _Food(0.5)),
  ('cinnamon', _Food(0.53)),
  ('cumin', _Food(0.42)),
  ('paprika', _Food(0.46)),
  ('turmeric', _Food(0.63)),
  ('nutmeg', _Food(0.47)),
  ('cardamom', _Food(0.41)),
  ('ground coriander', _Food(0.36)),
  ('ground ginger', _Food(0.37)),
  ('chili powder', _Food(0.54)),
  ('chilli powder', _Food(0.54)),
  ('garlic powder', _Food(0.63)),
  ('onion powder', _Food(0.5)),
  ('black pepper', _Food(0.47)),
  ('white pepper', _Food(0.5)),
  ('oregano', _Food(0.2)),
  ('thyme', _Food(0.2)),
  ('dried basil', _Food(0.15)),
  ('dried mint', _Food(0.2)),
  ('dried parsley', _Food(0.1)),
  ('chili flakes', _Food(0.5)),
  ('chilli flakes', _Food(0.5)),
  ('red pepper flakes', _Food(0.5)),
  ('curry powder', _Food(0.5)),
  ('ground cloves', _Food(0.45)),
  ('saffron', _Food(0.14)),
  ('sumac', _Food(0.6)),
  // Persian names
  ('کره بادام زمینی', _Food(1.09)),
  ('کره', _Food(0.96)),
  ('آرد', _Food(0.53)),
  ('پودر قند', _Food(0.51)),
  ('شکر', _Food(0.85)),
  ('برنج', _Food(0.78)),
  ('نمک', _Food(1.22)),
  ('شیر', _Food(1.03, liquid: true)),
  ('آب', _Food(1.0, liquid: true)),
  ('روغن', _Food(0.92, liquid: true)),
  ('سرکه', _Food(1.01, liquid: true)),
  ('سس سویا', _Food(1.15, liquid: true)),
  ('سویا سس', _Food(1.15, liquid: true)),
  ('خامه', _Food(1.0, liquid: true)),
  ('ماست', _Food(1.04)),
  ('عسل', _Food(1.42)),
  ('رب', _Food(1.1)),
  ('دارچین', _Food(0.53)),
  ('زردچوبه', _Food(0.63)),
  ('زیره', _Food(0.42)),
  ('پاپریکا', _Food(0.46)),
  ('فلفل سیاه', _Food(0.47)),
  ('پودر سیر', _Food(0.63)),
  ('ارگانو', _Food(0.2)),
  ('پونه کوهی', _Food(0.2)),
  ('آویشن', _Food(0.2)),
  ('نعناع خشک', _Food(0.2)),
  ('شوید خشک', _Food(0.2)),
  ('جعفری خشک', _Food(0.1)),
  ('ریحان خشک', _Food(0.15)),
  ('پودر فلفل قرمز', _Food(0.54)),
  ('فلفل قرمز', _Food(0.54)),
  ('پودر زنجبیل', _Food(0.37)),
  ('پودر پیاز', _Food(0.5)),
  ('پودر کاری', _Food(0.5)),
  ('جوز هندی', _Food(0.47)),
  ('هل', _Food(0.41)),
  ('زعفران', _Food(0.14)),
  ('سماق', _Food(0.6)),
  ('نشاسته ذرت', _Food(0.54)),
  ('جوش شیرین', _Food(0.97)),
  ('بکینگ پودر', _Food(0.81)),
  ('پودر کاکائو', _Food(0.36)),
  ('عدس', _Food(0.81)),
  ('جو دوسر', _Food(0.38)),
  ('گردو', _Food(0.5)),
  ('بادام', _Food(0.6)),
  ('پسته', _Food(0.52)),
  ('کشمش', _Food(0.61)),
  ('پنیر پارمزان', _Food(0.42)),
  ('پنیر', _Food(0.48)),
  ('نشاسته', _Food(0.54)),
];

final _foodPatterns = [
  for (final (name, food) in _foods)
    (
      name,
      name.codeUnits.every((c) => c < 128)
          ? RegExp('\\b${RegExp.escape(name)}(?:s|es)?\\b')
          // Persian names: a whole word between spaces (\b only knows Latin letters)
          : RegExp('(?:^|\\s)${RegExp.escape(name)}(?=\\s|\$)'),
      food,
    ),
];

/// The ingredient in [rest] (" plain flour, sifted"), looked up by its words before any comma or bracket.
(String, _Food)? _foodIn(String rest) {
  var words = rest.toLowerCase().replaceAll('\u200c', ' ');
  final cut = words.indexOf(RegExp(r'[,(،]'));
  if (cut >= 0) words = words.substring(0, cut);
  for (final (name, pattern, food) in _foodPatterns) {
    if (pattern.hasMatch(words)) return (name, food);
  }
  return null;
}

/// The ingredient line as it should be shown: its amount multiplied by [factor] and, unless [units] is
/// [Units.asWritten], in metric or US measures. [grams] is what the whole line weighs as the recipe wrote it, when
/// the nutrition estimate knows; it turns spoons and cups of something not in the table above into grams.
/// A line that can't be converted (no amount, a pinch, a can, a Persian line) is only scaled.
String showIngredient(String text, {double factor = 1, Units units = Units.asWritten, double? grams}) {
  final eastern = readEasternAmount(text);
  if (eastern != null) return _showEastern(eastern, factor, units, grams);
  if (units == Units.asWritten) return scaleIngredient(text, factor);
  final amount = readAmount(text);
  final unit = amount?.unit;
  if (amount == null || unit == null) return scaleIngredient(text, factor);
  final low = amount.low * factor;
  final high = amount.high == null ? null : amount.high! * factor;
  final food = _foodIn(amount.rest);
  final converted = units == Units.metric
      ? _toMetric(unit, low, high, food, grams == null ? null : grams * factor)
      : _toUs(unit, low, high, food, grams == null ? null : grams * factor);
  if (converted == null) return scaleIngredient(text, factor);
  return '${amount.leading}$converted${amount.rest}';
}

double? _times(double? value, double by) => value == null ? null : value * by;

/// A Persian or Arabic line: scaled, converted with the same rules, and written back in its own digits and words
/// ("۸۰۰ گرم گوشت گوساله" in US measures is "۱.۷۵ پوند گوشت گوساله").
String _showEastern(EasternAmount amount, double factor, Units units, double? grams) {
  final unit = amount.unit;
  if (units == Units.asWritten || unit == null) return scaleEastern(amount, factor);
  final low = amount.low * factor;
  final high = _times(amount.high, factor);
  final found = _foodIn(amount.name);
  final converted = units == Units.metric
      ? _toMetric(unit, low, high, found, grams == null ? null : grams * factor)
      : _toUs(unit, low, high, found, grams == null ? null : grams * factor);
  if (converted == null) return scaleEastern(amount, factor);
  // "1¾ lb", "200–400 g", "7 fl oz": its numbers, then its unit
  final fluid = converted.endsWith(' fl oz');
  final cut = fluid ? converted.length - ' fl oz'.length : converted.lastIndexOf(' ');
  final numbers = converted.substring(0, cut).split('–');
  final label = fluid ? 'oz' : switch (converted.substring(cut + 1)) { 'L' => 'l', final other => other };
  return amount.rebuild(_decimal(numbers.first), numbers.length > 1 ? _decimal(numbers[1]) : null, amount.unitWords(label));
}

/// "1¾" → "1.75", "⅓" → "0.33": Persian and Arabic recipes write decimals, not fraction signs.
String _decimal(String text) {
  final value = parseNumber(text);
  return value == null ? text : _trim(value, 2);
}

String? _toMetric(String unit, double low, double? high, (String, _Food)? found, double? grams) {
  if (_metricUnits.contains(unit)) return null;
  final food = found?.$2;
  if (unit == 'stick') {
    return found?.$1 == 'butter' ? _metricWeight(low * _gramsPerStickOfButter, _times(high, _gramsPerStickOfButter)) : null;
  }
  // "6 oz milk" in a US recipe is fluid ounces
  if (unit == 'oz' && food != null && food.liquid) {
    return _metricVolume(low * _mlPer['floz']!, _times(high, _mlPer['floz']!));
  }
  final gramsPer = _gramsPer[unit];
  if (gramsPer != null) return _metricWeight(low * gramsPer, _times(high, gramsPer));
  final mlPer = _mlPer[unit];
  if (mlPer == null) return null;
  if (food != null) {
    return food.liquid
        ? _metricVolume(low * mlPer, _times(high, mlPer))
        : _metricWeight(low * mlPer * food.gramsPerMl, _times(high, mlPer * food.gramsPerMl));
  }
  if (grams != null && grams > 0 && high == null) return _metricWeight(grams, null);
  // a spoon of something we can't weigh stays a spoon: metric kitchens use them too
  if (unit == 'tsp' || unit == 'tbsp') return null;
  return _metricVolume(low * mlPer, _times(high, mlPer));
}

String? _toUs(String unit, double low, double? high, (String, _Food)? found, double? grams) {
  // US means ounces: weights in oz and lb, liquids in fl oz, and spoons and cups of anything that can be weighed
  // turned into ounces, the way metric turns them into grams (asked 18 Dec: "as is, gram, and O's").
  if (unit == 'oz' || unit == 'lb' || unit == 'floz' || unit == 'mg') return null;
  final food = found?.$2;
  if (unit == 'stick') {
    return found?.$1 == 'butter' ? _usWeight(low * _gramsPerStickOfButter, _times(high, _gramsPerStickOfButter)) : null;
  }
  final gramsPer = _gramsPer[unit];
  if (gramsPer != null) {
    return food != null && food.liquid
        ? _usFluid(low * gramsPer / food.gramsPerMl, _times(high, gramsPer / food.gramsPerMl))
        : _usWeight(low * gramsPer, _times(high, gramsPer));
  }
  final mlPer = _mlPer[unit];
  if (mlPer == null) return null;
  if (food != null) {
    return food.liquid
        ? _usFluid(low * mlPer, _times(high, mlPer))
        : _usWeight(low * mlPer * food.gramsPerMl, _times(high, mlPer * food.gramsPerMl));
  }
  if (grams != null && grams > 0 && high == null) return _usWeight(grams, null);
  if (unit == 'ml' || unit == 'l') return _usFluid(low * mlPer, _times(high, mlPer));
  // a spoon or cup of something that can't be weighed stays as it is
  return null;
}

String _trim(double value, int places) {
  var text = value.toStringAsFixed(places);
  if (text.contains('.')) {
    text = text.replaceFirst(RegExp(r'0+$'), '').replaceFirst(RegExp(r'\.$'), '');
  }
  return text;
}

/// A metric number the way a cook reads it: 3.5 g, 28 g, 225 g, 240 ml.
String _metricNumber(double value, {required bool volume}) {
  if (value < 1) {
    final text = _trim(value, 1);
    return text == '0' ? '0.1' : text;
  }
  if (value < 10) return _trim((value * 2).round() / 2, 1);
  if (value < 25 || (!volume && value < 100)) return value.round().toString();
  if (value < 100) return ((value / 5).round() * 5).toString();
  return volume ? ((value / 10).round() * 10).toString() : ((value / 5).round() * 5).toString();
}

String _big(double value) => _trim((value / 1000 * 20).round() / 20, 2);

String _metricWeight(double low, double? high) {
  final kilos = (high ?? low) >= 1000;
  String one(double grams) => kilos ? _big(grams) : _metricNumber(grams, volume: false);
  final number = high == null ? one(low) : '${one(low)}–${one(high)}';
  return '$number ${kilos ? 'kg' : 'g'}';
}

String _metricVolume(double low, double? high) {
  final litres = (high ?? low) >= 1000;
  String one(double ml) => litres ? _big(ml) : _metricNumber(ml, volume: true);
  final number = high == null ? one(low) : '${one(low)}–${one(high)}';
  return '$number ${litres ? 'L' : 'ml'}';
}

const _quarterSteps = [0.0, 1 / 4, 1 / 2, 3 / 4, 1.0];
const _quarterGlyphs = ['', '¼', '½', '¾', ''];
const _halfSteps = [0.0, 1 / 2, 1.0];
const _halfGlyphs = ['', '½', ''];

/// [value] rounded to the nearest of the fractions in [steps], written with fraction glyphs: 1¾, ⅓, 2.
/// Never 0: anything smaller shows as the smallest step.
String _fraction(double value, List<double> steps, List<String> glyphs) {
  var whole = value.floor();
  final rest = value - whole;
  var best = 0;
  for (var i = 1; i < steps.length; i++) {
    if ((steps[i] - rest).abs() < (steps[best] - rest).abs()) best = i;
  }
  if (best == steps.length - 1) {
    whole += 1;
    best = 0;
  }
  if (whole == 0 && best == 0) return glyphs[1];
  if (best == 0) return '$whole';
  return whole == 0 ? glyphs[best] : '$whole${glyphs[best]}';
}

/// Liquids in fluid ounces: "7 fl oz", "½ fl oz", "0.2 fl oz".
String _usFluid(double lowMl, double? highMl) {
  String one(double ml) {
    final ounces = ml / _mlPer['floz']!;
    if (ounces < 1) {
      final text = _trim(ounces, 1);
      return text == '0' ? '0.1' : text;
    }
    return ounces < 4 ? _fraction(ounces, _quarterSteps, _quarterGlyphs) : _fraction(ounces, _halfSteps, _halfGlyphs);
  }

  final number = highMl == null ? one(lowMl) : '${one(lowMl)}–${one(highMl)}';
  return '$number fl oz';
}

String _usWeight(double lowGrams, double? highGrams) {
  final pounds = (highGrams ?? lowGrams) >= _gramsPer['lb']!;
  String one(double grams) {
    if (pounds) return _fraction(grams / _gramsPer['lb']!, _quarterSteps, _quarterGlyphs);
    final ounces = grams / _gramsPer['oz']!;
    if (ounces < 1) {
      final text = _trim(ounces, 1);
      return text == '0' ? '0.1' : text;
    }
    return ounces < 4 ? _fraction(ounces, _quarterSteps, _quarterGlyphs) : _fraction(ounces, _halfSteps, _halfGlyphs);
  }

  final number = highGrams == null ? one(lowGrams) : '${one(lowGrams)}–${one(highGrams)}';
  return '$number ${pounds ? 'lb' : 'oz'}';
}

final _degreeTemperature = RegExp(
  r'(\d{2,3})\s*(?:°|º|˚|degrees?\s+)\s*(c|f|celsius|fahrenheit|centigrade)\b',
  caseSensitive: false,
);
final _bareTemperature = RegExp(r'\b(\d{3})\s?([CF])\b');

/// Oven and cooking temperatures in a step, in °C for [Units.metric] and °F for [Units.us]: "Bake at 350°F" →
/// "Bake at 175°C". Oven temperatures round to 5 °C or 25 °F; lower ones (a roast's inside) to the degree.
String showTemperatures(String text, Units units) {
  if (units == Units.asWritten) return text;
  String convert(Match match) {
    final value = double.parse(match.group(1)!);
    final fahrenheit = match.group(2)!.toLowerCase().startsWith('f');
    if (units == Units.metric && fahrenheit) {
      final celsius = (value - 32) * 5 / 9;
      return '${celsius >= 100 ? (celsius / 5).round() * 5 : celsius.round()}°C';
    }
    if (units == Units.us && !fahrenheit) {
      final f = value * 9 / 5 + 32;
      return '${f >= 250 ? (f / 25).round() * 25 : f.round()}°F';
    }
    return match.group(0)!;
  }

  return _persianTemperatures(
    text.replaceAllMapped(_degreeTemperature, convert).replaceAllMapped(_bareTemperature, convert),
    units,
  );
}

const _easternDegrees = r'([0-9۰-۹٠-٩]{2,3})';
final _persianFahrenheit = RegExp('$_easternDegrees\\s*درجه\\s*فارنهایت');
final _persianCelsius = RegExp(
  '$_easternDegrees\\s*درجه(?:\\s*(?:سانتی‌گراد|سانتیگراد|سانتی گراد|سلسیوس))?(?!\\s*فارنهایت)',
);

/// "دمای ۱۸۰ درجه" (Persian recipes mean °C) is "دمای ۳۵۰ درجه فارنهایت" in US measures, and back.
String _persianTemperatures(String text, Units units) {
  if (units == Units.us) {
    return text.replaceAllMapped(_persianCelsius, (match) {
      final f = double.parse(toWestern(match.group(1)!)) * 9 / 5 + 32;
      final shown = f >= 250 ? (f / 25).round() * 25 : f.round();
      return '${writeDigits('$shown', digitsOf(match.group(1)!))} درجه فارنهایت';
    });
  }
  return text.replaceAllMapped(_persianFahrenheit, (match) {
    final c = (double.parse(toWestern(match.group(1)!)) - 32) * 5 / 9;
    final shown = c >= 100 ? (c / 5).round() * 5 : c.round();
    return '${writeDigits('$shown', digitsOf(match.group(1)!))} درجه سانتی‌گراد';
  });
}
