import 'package:dishstash/util/evening.dart';
import 'package:dishstash/util/pantry.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('the evenings become alarms at the time picked, the past ones left out', () {
    final now = DateTime(2027, 3, 9, 18);
    final evenings = [
      {'day': '2027-03-08', 'title': 'Past', 'body': ''},
      {'day': '2027-03-09', 'title': 'Tonight', 'body': 'Soak the beans.'},
      {'day': 'not a day', 'title': 'Broken', 'body': ''},
      {'day': '2027-03-12', 'title': 'Friday', 'body': 'Marinate.'},
    ];
    final alarms = EveningReminder.alarms(evenings, 19 * 60 + 30, now);
    expect(alarms.map((a) => a['title']), ['Tonight', 'Friday']);
    expect(alarms.first, {'at': DateTime(2027, 3, 9, 19, 30).millisecondsSinceEpoch, 'title': 'Tonight', 'body': 'Soak the beans.'});
    expect(EveningReminder.alarms(evenings, 17 * 60, now).map((a) => a['title']), ['Friday'], reason: 'five o\'clock is over');
  });

  test('the time in words', () {
    expect(EveningReminder.timeOf(19 * 60), '7:00 pm');
    expect(EveningReminder.timeOf(5), '12:05 am');
    expect(EveningReminder.timeOf(12 * 60 + 30), '12:30 pm');
  });

  test('what stayed off the grocery list', () {
    expect(stayedOff(null), '');
    expect(stayedOff(<String>[]), '');
    expect(stayedOff(['salt']), ' Always at home, so left off: salt.');
    expect(stayedOff(['salt', 'oil']), ' Always at home, so left off: salt and oil.');
    expect(stayedOff(['salt', 'oil', 'garlic', 'rice']), ' Always at home, so left off: salt, oil, garlic and 1 more.');
  });
}
