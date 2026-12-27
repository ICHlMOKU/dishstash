/// The reminder the evening before: when something on tomorrow's plan has to be soaked, marinated overnight or taken
/// out of the freezer. The server finds what (from the recipes' own words); this phone keeps the next two weeks as
/// alarms, so it reminds with the app closed too. They are looked up again whenever the app or the plan is opened.
library;

import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api/api.dart';
import '../native.dart';
import 'app_log.dart';
import 'format.dart';

class EveningReminder extends ChangeNotifier {
  EveningReminder._();

  static final instance = EveningReminder._();
  static const _key = 'evening_reminder';

  /// Minutes after midnight, or null when it's off.
  int? at;
  String _set = '';

  Future<void> load() async {
    at = (await SharedPreferences.getInstance()).getInt(_key);
    notifyListeners();
  }

  /// False when the phone doesn't let this app show messages.
  Future<bool> turnOn(int minutes, Api api) async {
    if (!await Native.mayNotify()) return false;
    at = minutes;
    _set = '';
    notifyListeners();
    await (await SharedPreferences.getInstance()).setInt(_key, minutes);
    AppLog.info('Reminder the evening before: on, at ${timeOf(minutes)}');
    await refresh(api);
    return true;
  }

  Future<void> turnOff() async {
    if (at != null) AppLog.info('Reminder the evening before: off');
    at = null;
    _set = '';
    notifyListeners();
    await (await SharedPreferences.getInstance()).remove(_key);
    await Native.setEvenings('[]');
  }

  /// Signed out: nobody's meals are on this phone any more. The choice stays for whoever signs in next.
  Future<void> forget() async {
    _set = '';
    if (at != null) await Native.setEvenings('[]');
  }

  /// Asks the server what the coming evenings need and sets the phone's alarms to it.
  Future<void> refresh(Api api) async {
    final minutes = at;
    if (minutes == null) return;
    final List<Map<String, dynamic>> evenings;
    try {
      final answer = await api.get('/api/plan/evenings', query: {'start': dayKey(DateTime.now()), 'days': '14'}) as Map;
      evenings = alarms(answer['evenings'] as List? ?? const [], minutes, DateTime.now());
    } catch (_) {
      return; // no connection, or a server from before this: what was set stays
    }
    if (at != minutes) return;
    final next = jsonEncode(evenings);
    if (next == _set) return;
    _set = next;
    await Native.setEvenings(next);
    AppLog.info('Reminders set for ${evenings.length} evening${evenings.length == 1 ? '' : 's'}', details: evenings.map((e) => e['title']).join(' · '));
  }

  /// The server's evenings as alarms at [minutes] after midnight; the ones already past are left out.
  static List<Map<String, dynamic>> alarms(List<dynamic> evenings, int minutes, DateTime now) => [
        for (final evening in evenings.whereType<Map>())
          if (DateTime.tryParse('${evening['day']}') case final day?)
            if (DateTime(day.year, day.month, day.day, minutes ~/ 60, minutes % 60) case final moment when moment.isAfter(now))
              {'at': moment.millisecondsSinceEpoch, 'title': '${evening['title']}', 'body': '${evening['body']}'},
      ];

  /// "7:00 pm".
  static String timeOf(int minutes) {
    final hour = minutes ~/ 60;
    return '${hour % 12 == 0 ? 12 : hour % 12}:${(minutes % 60).toString().padLeft(2, '0')} ${hour < 12 ? 'am' : 'pm'}';
  }
}
