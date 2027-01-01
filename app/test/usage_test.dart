import 'package:dishstash/util/usage.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final today = DateTime(2027, 1, 1);
  List<(DateTime, int)> days(int n) => [for (var i = n - 1; i >= 0; i--) (DateTime(today.year, today.month, today.day - i), i == 0 ? 5 : 1)];

  test('a bar a day, and a bar a week for a long time', () {
    final month = usageBars(days(30));
    expect([month.length, month.first.tick, month.last.name, month.last.uses], [30, '3 Dec', 'today', 5]);
    expect(month[28].name, 'on Thursday 31 December');
    final long = usageBars(days(90));
    expect([long.length, long.last.uses, long.last.name, long.first.uses], [13, 11, 'from 26 Dec to 1 Jan', 6]);
    expect(long.fold(0, (n, b) => n + b.uses), 94);
  });

  test('said in words', () {
    expect(usageChanged(12, 10, 7), '2 more than the 7 days before.');
    expect(usageChanged(1, 10, 30), '9 fewer than the 30 days before.');
    expect(usageChanged(3, 3, 30), 'As many as the 30 days before.');
    expect(usageChanged(3, null, 30), 'Nothing to compare it with yet.');
    expect([for (final n in [0, 999, 1000, 1540, 12600, 999600, 2340000]) shortNumber(n)], ['0', '999', '1k', '1.5k', '13k', '1M', '2.3M']);
    expect([countUses(1), countUses(2)], ['1 use', '2 uses']);
  });
}
