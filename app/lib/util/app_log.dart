import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// The version this app was built as (the build passes it in); "dev" for a local build.
const String appVersion = String.fromEnvironment('APP_VERSION', defaultValue: 'dev');

/// One line of the phone's log. The same problem logged again soon after is kept as one line with a [count].
class LogLine {
  LogLine(this.time, this.level, this.source, this.message, {this.count = 1, DateTime? first, this.task = '', this.result = ''}) : first = first ?? time;

  factory LogLine.fromJson(Map<String, dynamic> json) {
    final time = DateTime.tryParse(json['time']?.toString() ?? '')?.toLocal() ?? DateTime.now();
    return LogLine(
      time,
      json['level']?.toString() ?? 'info',
      json['source']?.toString() ?? '',
      json['message']?.toString() ?? '',
      count: (json['count'] as num?)?.toInt() ?? 1,
      first: DateTime.tryParse(json['first']?.toString() ?? '')?.toLocal(),
      task: json['task']?.toString() ?? '',
      result: json['result']?.toString() ?? '',
    );
  }

  /// When it last happened.
  final DateTime time;

  /// "info", "warning" or "error".
  final String level;

  /// What wrote it: "app", "server" (a request to your server) or "crash".
  final String source;

  /// What happened on the first line, and the details under it.
  final String message;

  String get title => message.split('\n').first;

  String get details => message.contains('\n') ? message.substring(message.indexOf('\n') + 1) : '';

  /// The server's lines about saving one recipe carry the same task, and the one that ends it how it went.
  final String task;
  final String result;

  /// How many times it happened, from [first] to [time].
  final int count;
  final DateTime first;

  bool get isProblem => level == 'warning' || level == 'error' || level == 'critical';

  Map<String, dynamic> toJson() => {
        'time': time.toUtc().toIso8601String(),
        'level': level,
        'source': source,
        'message': message,
        if (count > 1) 'count': count,
        if (count > 1) 'first': first.toUtc().toIso8601String(),
      };

  static String _clock(DateTime time) => time.toIso8601String().substring(0, 19).replaceFirst('T', ' ');

  String asText() {
    final repeats = count > 1 ? ' (×$count since ${_clock(first)})' : '';
    final under = details.isEmpty ? '' : '\n    ${details.replaceAll('\n', '\n    ')}';
    return '${_clock(time)} ${level.toUpperCase()} $source: $title$repeats$under';
  }
}

/// What this phone did and what went wrong: failed requests to the server, errors and crashes.
/// The last 1,000 lines are kept on the phone, so they are still there after the app restarts.
class AppLog {
  AppLog._();

  static const _keep = 1000;
  static const _key = 'app_log';
  static const _lookBack = 20;
  static const _repeatWindow = Duration(minutes: 10);
  static final List<LogLine> _lines = [];
  static bool _queued = false;
  static Future<void> _saved = Future<void>.value();

  static final _secrets = RegExp(r'(AIza[0-9A-Za-z_\-]{20,}|sk-[A-Za-z0-9_\-]{16,}|Bearer\s+[A-Za-z0-9._\-]{16,})');

  // links that let anyone in: what stands before the secret stays, so the line still says what it was
  static final _grants = RegExp(
      r'([?&](?:t|s|token|code|state)=|/(?:s|join|invite|invites|shared|import|export|restore|backup)/(?=[\w-]{10,}(?![\w.-]))|//(?=[^/@\s:]+:[^/@\s]+@))([^&\s"/]{6,})');

  static String _hide(String text) => text.replaceAll(_secrets, '[hidden]').replaceAllMapped(_grants, (found) => '${found[1]}[hidden]');

  static List<LogLine> get lines => List.unmodifiable(_lines);

  static Future<void> load() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final saved = prefs.getStringList(_key) ?? const [];
      _lines
        ..clear()
        ..addAll(saved.map((item) => LogLine.fromJson(Map<String, dynamic>.from(jsonDecode(item) as Map))));
    } catch (_) {
      // An unreadable old log is simply started again.
      _lines.clear();
    }
  }

  /// What this phone is and what it's connected to, shown above the log and sent with it: "Phone", "Server"…
  static final facts = ValueNotifier<Map<String, String>>({'App': 'Dishstash $appVersion'});

  static void fact(String name, String value) {
    if (value.isEmpty || facts.value[name] == value) return;
    facts.value = {...facts.value, name: _hide(value)};
  }

  static String factsText() => facts.value.entries.map((fact) => '${fact.key}: ${fact.value}').join('\n');

  static void info(String message, {String source = 'app', String details = ''}) => _add('info', source, _with(message, details));

  static void warning(String message, {String source = 'app', String details = ''}) => _add('warning', source, _with(message, details));

  static String _with(String message, String details) => details.isEmpty ? message : '$message\n$details';

  static void error(Object error, [StackTrace? stack, String source = 'app']) {
    final where = stack == null ? '' : '\n${stack.toString().split('\n').take(8).join('\n')}';
    _add('error', source, '$error$where');
  }

  static void _add(String level, String source, String message) {
    final now = DateTime.now();
    final text = _hide(message);
    final repeat = _recentSame(level, source, text, now);
    if (repeat != null) {
      // A screen retrying while the server can't be reached writes the same problem every few seconds:
      // keep it as one line, moved to the end, with a count and the time it started.
      final old = _lines.removeAt(repeat);
      _lines.add(LogLine(now, level, source, text, count: old.count + 1, first: old.first));
    } else {
      _lines.add(LogLine(now, level, source, text));
    }
    if (_lines.length > _keep) _lines.removeRange(0, _lines.length - _keep);
    _queueSave();
  }

  /// Where the same problem is among the last few lines, if it last happened in the past ten minutes.
  static int? _recentSame(String level, String source, String message, DateTime now) {
    if (level != 'warning' && level != 'error') return null;
    for (var i = _lines.length - 1; i >= 0 && i >= _lines.length - _lookBack; i--) {
      final line = _lines[i];
      if (line.level == level && line.source == source && line.title == message.split('\n').first) {
        return now.difference(line.time) <= _repeatWindow ? i : null;
      }
    }
    return null;
  }

  /// Writes the log to the phone after the current write; many lines added at once are written together.
  static void _queueSave() {
    if (_queued) return;
    _queued = true;
    _saved = _saved.then((_) async {
      _queued = false;
      try {
        final prefs = await SharedPreferences.getInstance();
        await prefs.setStringList(_key, _lines.map((line) => jsonEncode(line.toJson())).toList());
      } catch (_) {
        // Keeping the log must never get in the way of the app.
      }
    });
  }

  /// Finishes writing the log to the phone.
  static Future<void> flush() => _saved;

  static Future<void> clear() async {
    _lines.clear();
    _queueSave();
    await flush();
  }

  static String asText() => _lines.map((line) => line.asText()).join('\n');
}
