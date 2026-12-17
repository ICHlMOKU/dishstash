import 'package:dishstash/util/app_log.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    await AppLog.clear();
  });

  test('the phone log keeps problems, hides keys and is saved for next time', () async {
    AppLog.info('Dishstash started');
    AppLog.warning('POST /api/settings/ai/gemini/test: 400 key AIzaSyA1234567890abcdefghijklmnop refused', source: 'server');
    AppLog.error(StateError('broken'), StackTrace.current, 'crash');
    final lines = AppLog.lines;
    expect(lines.map((line) => line.level), ['info', 'warning', 'error']);
    expect(lines[1].message, contains('[hidden]'));
    expect(lines[1].message, isNot(contains('AIzaSy')));
    expect(lines.where((line) => line.isProblem), hasLength(2));
    expect(AppLog.asText(), contains('WARNING server: POST /api/settings/ai/gemini/test'));

    await AppLog.flush();
    await AppLog.load();
    expect(AppLog.lines, hasLength(3));
  });

  test('only the newest 400 lines are kept', () {
    for (var i = 0; i < 450; i++) {
      AppLog.info('line $i');
    }
    expect(AppLog.lines, hasLength(400));
    expect(AppLog.lines.first.message, 'line 50');
  });

  test('the same problem again and again is one line with a count, saved with it', () async {
    for (var i = 0; i < 5; i++) {
      AppLog.warning("GET /api/lists/1: can't reach the server (Failed host lookup: 'a.example.com')", source: 'server');
      AppLog.warning("GET /api/imports: can't reach the server (Failed host lookup: 'a.example.com')", source: 'server');
    }
    AppLog.info('Dishstash started');
    AppLog.info('Dishstash started');
    final lines = AppLog.lines;
    expect(lines.map((line) => line.count), [5, 5, 1, 1], reason: 'only problems are counted; each start stays its own line');
    expect(lines.first.first.isAfter(lines.first.time), isFalse);
    expect(AppLog.asText(), contains("(Failed host lookup: 'a.example.com') (×5 since "));

    await AppLog.flush();
    await AppLog.load();
    expect(AppLog.lines.map((line) => line.count), [5, 5, 1, 1]);
    expect(AppLog.lines.first.first, lines.first.first);
  });
}
