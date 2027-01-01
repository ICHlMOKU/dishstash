/// What a day's meals add up to, when food goes off and how stars are written. The same rules as on the web page
/// (server/app/web/logic/eating.js).
library;

import '../api/models.dart';
import 'format.dart';

class DayTotal {
  double kcal = 0, protein = 0, carbs = 0, fat = 0;

  /// How many meals are counted, and how many recipes' nutrition isn't known.
  int meals = 0, left = 0;
}

/// One serving of each meal.
DayTotal dayTotal(Iterable<PlanEntry> entries) {
  final total = DayTotal();
  for (final entry in entries) {
    final recipe = entry.recipe;
    if (recipe == null) continue;
    final serving = recipe.serving;
    if (serving == null) {
      total.left++;
      continue;
    }
    total
      ..meals += 1
      ..kcal += serving.kcal
      ..protein += serving.protein ?? 0
      ..carbs += serving.carbs ?? 0
      ..fat += serving.fat ?? 0;
  }
  return total;
}

/// The average of the days that have something counted, with [DayTotal.meals] as the number of those days; null when none has.
DayTotal? weekAverage(List<DayTotal> days) {
  final counted = days.where((d) => d.meals > 0).toList();
  if (counted.isEmpty) return null;
  double mean(double Function(DayTotal) of) => counted.fold<double>(0, (sum, d) => sum + of(d)) / counted.length;
  return DayTotal()
    ..kcal = mean((d) => d.kcal)
    ..protein = mean((d) => d.protein)
    ..carbs = mean((d) => d.carbs)
    ..fat = mean((d) => d.fat)
    ..meals = counted.length
    ..left = days.fold(0, (sum, d) => sum + d.left);
}

/// What somebody wants to eat in a day; null for what they don't count.
class DayTarget {
  const DayTarget({this.kcal, this.protein, this.carbs});

  factory DayTarget.fromJson(Object? json) {
    int? at(String name) => json is Map && json[name] is num ? (json[name] as num).toInt() : null;
    return DayTarget(kcal: at('kcal'), protein: at('protein'), carbs: at('carbs'));
  }

  final int? kcal, protein, carbs;

  bool get isEmpty => kcal == null && protein == null && carbs == null;
}

String whole(num value) => value.round().toString().replaceAllMapped(RegExp(r'(?<=\d)(?=(\d{3})+$)'), (_) => ',');

/// What's still to go in a day, or too much of it, and whether it is too much: "300 kcal left", "12 g protein to go".
List<(String, bool)> against(DayTotal total, DayTarget? target) {
  if (target == null) return const [];
  final out = <(String, bool)>[];
  if (target.kcal case final aim?) {
    final rest = (aim - total.kcal).round();
    out.add(rest >= 0 ? ('${whole(rest)} kcal left', false) : ('${whole(-rest)} kcal over', true));
  }
  if (target.protein case final aim?) {
    final rest = (aim - total.protein).round();
    out.add((rest > 0 ? '$rest g protein to go' : 'Enough protein', false));
  }
  if (target.carbs case final aim?) {
    final rest = (aim - total.carbs).round();
    out.add(rest >= 0 ? ('$rest g net carbs left', false) : ('${-rest} g net carbs over', true));
  }
  return out;
}

/// Something at home, with the day it goes off when that was given.
class HomeFood {
  const HomeFood(this.name, [this.goesOff]);

  factory HomeFood.fromJson(Map<String, dynamic> json) => HomeFood('${json['name'] ?? ''}', DateTime.tryParse('${json['goes_off'] ?? ''}'));

  final String name;
  final DateTime? goesOff;

  Map<String, dynamic> toJson() => {'name': name, 'goes_off': goesOff == null ? null : dayKey(goesOff!)};

  /// How many days until then. Counted in days of the calendar, so a clock change in between makes no difference.
  int? daysLeft(DateTime today) => goesOff == null
      ? null
      : DateTime.utc(goesOff!.year, goesOff!.month, goesOff!.day).difference(DateTime.utc(today.year, today.month, today.day)).inDays;

  /// It has to be used now.
  bool soon(DateTime today) => (daysLeft(today) ?? 99) <= 3;

  String? words(DateTime today) {
    final left = daysLeft(today);
    return left == null ? null : _words(left);
  }

  static String _words(int left) => switch (left) {
        < -1 && final n => 'Went off ${-n} days ago',
        -1 => 'Went off yesterday',
        0 => 'Goes off today',
        1 => 'Goes off tomorrow',
        < 14 && final n => 'Goes off in $n days',
        final n => 'Good for ${(n / 7).round()} weeks',
      };
}

/// 4 → "4", 3.5 → "3.5"
String starsText(double? stars) => stars == null ? '' : (stars == stars.roundToDouble() ? '${stars.round()}' : stars.toStringAsFixed(1));
