// A day's meals, food that goes off and stars, the same as on the web page (server/tests/web/eating.mjs).
import 'package:dishstash/api/models.dart';
import 'package:dishstash/util/eating.dart';
import 'package:flutter_test/flutter_test.dart';

PlanEntry meal([Map<String, num?>? serving]) => PlanEntry.fromJson({
      'id': 1, 'day': '2027-01-01', 'slot': 'Dinner', 'note': '', 'recipe': {'id': 1, 'title': 'x', 'serving': serving},
    });

void main() {
  final day = dayTotal([
    meal({'kcal': 500, 'protein': 30.5, 'carbs': 40, 'fat': null}),
    meal({'kcal': 700, 'protein': 20, 'carbs': null, 'fat': 10}),
    meal(),
    PlanEntry(id: 2, day: '2027-01-01', slot: 'Lunch', note: 'Eating out'),
  ]);

  test("a day's meals", () {
    expect([day.kcal, day.protein, day.carbs, day.fat, day.meals, day.left], [1200, 50.5, 40, 10, 2, 1]);
    expect(against(day, const DayTarget(kcal: 1500, protein: 100, carbs: 20)), [('300 kcal left', false), ('50 g protein to go', false), ('20 g net carbs over', true)]);
    expect(against(day, const DayTarget(kcal: 1000, protein: 50)), [('200 kcal over', true), ('Enough protein', false)]);
    expect(against(day, null), isEmpty);
    expect(const DayTarget().isEmpty, isTrue);
    expect([0, 999, 1000, 1234567].map(whole), ['0', '999', '1,000', '1,234,567']);
  });

  test('a week', () {
    final mean = weekAverage([day, dayTotal([]), dayTotal([meal({'kcal': 800, 'protein': 9.5, 'carbs': 0})])])!;
    expect([mean.kcal, mean.protein, mean.carbs, mean.fat, mean.meals, mean.left], [1000, 30, 20, 5, 2, 1]);
    expect(weekAverage([dayTotal([])]), isNull);
  });

  test('when food goes off', () {
    final today = DateTime(2027, 2, 27, 23, 30);
    String? said(String date) => HomeFood('milk', DateTime.parse(date)).words(today);
    expect(['2027-02-20', '2027-02-26', '2027-02-27', '2027-02-28', '2027-03-02', '2027-03-12', '2027-03-20'].map(said), [
      'Went off 7 days ago', 'Went off yesterday', 'Goes off today', 'Goes off tomorrow', 'Goes off in 3 days', 'Goes off in 13 days', 'Good for 3 weeks',
    ]);
    expect(['2027-03-02', '2027-03-03'].map((d) => HomeFood('milk', DateTime.parse(d)).soon(today)), [true, false]);
    expect(const HomeFood('salt').words(today), isNull);
    expect(HomeFood.fromJson({'name': 'milk', 'goes_off': '2027-03-02'}).toJson(), {'name': 'milk', 'goes_off': '2027-03-02'});
  });

  test('stars', () => expect([5.0, 3.5, null].map(starsText), ['5', '3.5', '']));
}
