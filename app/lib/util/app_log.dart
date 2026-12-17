import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

/// The version this app was built as (the build passes it in); "dev" for a local build.
const String appVersion = String.fromEnvironment('APP_VERSION', defaultValue: 'dev');

/// One line of the phone's log.
class LogLine {
  LogLine(this.time, this.level, this.source, this.message);

  factory LogLine.fromJson(Map<String, dynamic> json) => LogLine(
        DateTime.tryParse(json['time']?.toString() ?? '')?.toLocal() ?? DateTime.now(),
        json['level']?.toString() ?? 'info',
        json['source']?.toString() ?? '',
        json['message']?.toString() ?? '',
      );

  final DateTime time;

  /// "info", "warning" or "error".
  final String level;

  /// What wrote it: "app", "server" (a request to your server) or "crash".
  final String source;
  final String message;

  bool get isProblem => level == 'warning' || level == 'error';

  Map<String, dynamic> toJson() => {'time': time.toUtc().toIso8601String(), 'level': level, 'source': source, 'message': message};

  String asText() => '${time.toIso8601String().substring(0, 19).replaceFirst('T', ' ')} ${level.toUpperCase()} $source: $message';
}

/// What this phone did and what went wrong: failed requests to the server, errors and crashes.
/// The last 400 lines are kept on the phone, so they are still there after the app restarts.
class AppLog {
  AppLog._();

  static const _keep = 400;
  static const _key = 'app_log';
  static final List<LogLine> _lines = [];
  static bool _queued = false;
  static Future<void> _saved = Future<void>.value();

  static final _secrets = RegExp(r'(AIza[0-9A-Za-z_\-]{20,}|sk-[A-Za-z0-9_\-]{16,}|Bearer\s+[A-Za-z0-9._\-]{16,})');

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

  static void info(String message, {String source = 'app'}) => _add('info', source, message);

  static void warning(String message, {String source = 'app'}) => _add('warning', source, message);

  static void error(Object error, [StackTrace? stack, String source = 'app']) {
    final where = stack == null ? '' : '\n${stack.toString().split('\n').take(8).join('\n')}';
    _add('error', source, '$error$where');
  }

  static void _add(String level, String source, String message) {
    _lines.add(LogLine(DateTime.now(), level, source, message.replaceAll(_secrets, '[hidden]')));
    if (_lines.length > _keep) _lines.removeRange(0, _lines.length - _keep);
    _queueSave();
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
