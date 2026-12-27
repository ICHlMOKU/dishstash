/// The cooking timers that are running. The phone's alarm rings them, so they ring with the app closed too; this
/// keeps the list the app shows, also after it was closed and opened again.
library;

import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../native.dart';
import 'app_log.dart';
import 'step_times.dart';

class CookTimer {
  CookTimer(this.id, this.label, this.endsAt);

  final int id;
  final String label;
  final DateTime endsAt;

  Duration get left {
    final left = endsAt.difference(DateTime.now());
    return left.isNegative ? Duration.zero : left;
  }

  bool get done => !endsAt.isAfter(DateTime.now());
}

class CookTimers extends ChangeNotifier {
  CookTimers._();

  static final instance = CookTimers._();

  final List<CookTimer> timers = [];
  Timer? _tick;

  Future<void> load() async {
    final prefs = await SharedPreferences.getInstance();
    try {
      final saved = jsonDecode(prefs.getString('cook_timers') ?? '[]') as List;
      timers
        ..clear()
        ..addAll([
          for (final t in saved.whereType<Map>())
            CookTimer(t['id'] as int, '${t['label']}', DateTime.fromMillisecondsSinceEpoch(t['ends'] as int)),
        ]);
    } on Object {
      timers.clear();
    }
    _drop();
    _run();
    notifyListeners();
  }

  /// Starts a timer. Says whether one is running now, and what to tell the person when it isn't the app's own.
  Future<(bool, String?)> start(String label, Duration time) async {
    final ends = DateTime.now().add(time);
    var id = ends.millisecondsSinceEpoch ~/ 1000 % 1000000000;
    while (timers.any((t) => t.id == id)) {
      id++;
    }
    final how = await Native.startTimer(id, label, ends, time);
    if (how == 'clock') {
      AppLog.info("Timer started in the phone's Clock app: ${shortTime(time)}", details: '$label · notifications are off for Dishstash');
      return (true, "Notifications are off for Dishstash, so your phone's Clock app runs this timer.");
    }
    if (how == 'none') {
      AppLog.warning("Timer not started: the phone wouldn't", details: '${shortTime(time)} · $label · notifications are off and no Clock app took it');
      return (false, "Your phone wouldn't start a timer. Allow notifications for Dishstash in the phone's settings.");
    }
    timers.add(CookTimer(id, label, ends));
    timers.sort((a, b) => a.endsAt.compareTo(b.endsAt));
    AppLog.info('Timer started: ${shortTime(time)}', details: '$label · rings at ${_at(ends)} · ${timers.length} running');
    _run();
    notifyListeners();
    await _save();
    return (true, null);
  }

  /// Stops it, or its ringing.
  Future<void> cancel(CookTimer timer) async {
    AppLog.info(
      timer.done ? 'Timer stopped after it rang' : 'Timer stopped with ${clock(timer.left)} left',
      details: '${timer.label} · was set for ${_at(timer.endsAt)}',
    );
    timers.removeWhere((t) => t.id == timer.id);
    _run();
    notifyListeners();
    await Native.cancelTimer(timer.id);
    await _save();
  }

  static String _at(DateTime time) => time.toIso8601String().substring(11, 19);

  final Set<int> _up = {};

  /// Notes in the log when a timer's time is up while the app is open.
  void _note() {
    for (final timer in timers) {
      if (timer.done && _up.add(timer.id)) AppLog.info("Timer's time is up", details: '${timer.label} · set for ${_at(timer.endsAt)}');
    }
  }

  /// Timers that rang more than half an hour ago are old news.
  void _drop() => timers.removeWhere((t) {
        final old = DateTime.now().difference(t.endsAt) > const Duration(minutes: 30);
        if (old) unawaited(Native.cancelTimer(t.id)); // its message goes too
        return old;
      });

  void _run() {
    if (timers.isEmpty) {
      _tick?.cancel();
      _tick = null;
      return;
    }
    _tick ??= Timer.periodic(const Duration(seconds: 1), (_) {
      _note();
      _drop();
      notifyListeners();
      if (timers.isEmpty) _run();
    });
  }

  Future<void> _save() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('cook_timers', jsonEncode([
      for (final t in timers) {'id': t.id, 'label': t.label, 'ends': t.endsAt.millisecondsSinceEpoch},
    ]));
  }
}
