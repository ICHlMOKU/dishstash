/// The numbers of the AI usage page. The web page has the same in server/app/web/logic/usage.js.
library;

/// One bar of the chart: a day, or a week when the time is long.
class UsageBar {
  const UsageBar(this.uses, this.tick, this.name);

  final int uses;

  /// Under the chart, "3 Dec"; and in a sentence, "on Wednesday 3 December".
  final String tick, name;
}

const _months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const _days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

String _tick(DateTime day) => '${day.day} ${_months[day.month - 1].substring(0, 3)}';

/// One bar a day; a longer time gets one a week, the last of them ending today.
List<UsageBar> usageBars(List<(DateTime, int)> days) {
  if (days.length <= 31) {
    return [
      for (final (i, (day, uses)) in days.indexed)
        UsageBar(uses, _tick(day), i == days.length - 1 ? 'today' : 'on ${_days[day.weekday - 1]} ${day.day} ${_months[day.month - 1]}'),
    ];
  }
  final weeks = <UsageBar>[];
  for (var end = days.length; end > 0; end -= 7) {
    final week = days.sublist(end < 7 ? 0 : end - 7, end);
    final first = _tick(week.first.$1);
    weeks.insert(0, UsageBar(week.fold(0, (n, d) => n + d.$2), first, week.length == 1 ? 'on $first' : 'from $first to ${_tick(week.last.$1)}'));
  }
  return weeks;
}

/// "12 more than the 30 days before."
String usageChanged(int total, int? before, int days) {
  if (before == null) return 'Nothing to compare it with yet.';
  final more = total - before;
  return more == 0 ? 'As many as the $days days before.' : '${more.abs()} ${more > 0 ? 'more' : 'fewer'} than the $days days before.';
}

/// 1234567 is "1.2M".
String shortNumber(int n) {
  if (n < 1000) return '$n';
  final (by, unit) = n < 999500 ? (1000, 'k') : (1000000, 'M');
  final value = n / by;
  if (value >= 10) return '${value.round()}$unit';
  final said = value.toStringAsFixed(1);
  return '${said.endsWith('.0') ? said.substring(0, said.length - 2) : said}$unit';
}

String countUses(int n) => n == 1 ? '1 use' : '$n uses';
