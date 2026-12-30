import 'dart:convert';

import 'package:dishstash/api/api.dart';
import 'package:dishstash/widgets/subtitles.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Asking the server how far the subtitles are: until they're there, but not forever.
void main() {
  late List<String> asked;
  late http.Response Function(String language, int turn) answer;

  http.Response state(String status, {String language = 'en', bool lines = false, String message = ''}) => http.Response(
        jsonEncode({
          'status': status, 'message': message, 'language': language, 'spoken_in': 'de', 'ready': <String>[],
          'lines': lines ? [{'from': 0, 'to': 3, 'text': 'In $language'}] : null,
        }),
        200,
      );

  SubtitleTrack track() {
    SharedPreferences.setMockInitialValues({});
    asked = [];
    return SubtitleTrack(
      Api('https://recipes.example.com', 'x', client: MockClient((request) async {
        if (request.method == 'POST') return state('working', language: (jsonDecode(request.body) as Map)['language'] as String);
        final language = request.url.queryParameters['language']!;
        asked.add(language);
        return answer(language, asked.length);
      })),
      1,
    );
  }

  testWidgets('a recipe that is gone: it says so and stops asking', (tester) async {
    answer = (_, turn) => turn == 1 ? state('working') : http.Response('{"detail": "That recipe isn\'t in your recipes."}', 404);
    final subtitles = track();
    subtitles.pick('en');
    await tester.pump(const Duration(seconds: 60));
    await tester.pump(const Duration(seconds: 60));
    await tester.pump(const Duration(seconds: 60));
    expect(asked, hasLength(2));
    expect((subtitles.language, subtitles.working, subtitles.message), (null, false, "That recipe isn't in your recipes."));
    subtitles.dispose();
  });

  testWidgets('the server is away for a while: it goes on; away for good: it stops and can be asked again', (tester) async {
    var back = false;
    answer = (_, turn) => back ? state('done', lines: true) : http.Response('', turn.isEven ? 500 : 502);
    final subtitles = track();
    subtitles.pick('en');
    for (var i = 0; i < 4; i++) {
      await tester.pump(const Duration(seconds: 5));
    }
    expect(subtitles.working, isTrue);
    back = true;
    await tester.pump(const Duration(seconds: 5));
    expect((subtitles.working, subtitles.at(const Duration(seconds: 1))), (false, 'In en'));

    back = false;
    subtitles.pick('fr');
    for (var i = 0; i < 40; i++) {
      await tester.pump(const Duration(seconds: 5));
    }
    final count = asked.length;
    expect(subtitles.message, contains("doesn't answer"));
    await tester.pump(const Duration(minutes: 5));
    expect(asked, hasLength(count));
    back = true;
    subtitles.pick('fr');
    await tester.pump(const Duration(seconds: 3));
    expect(subtitles.working, isFalse);
    subtitles.dispose();
  });

  testWidgets('a long wait is fine; changing, switching off or closing asks nothing more', (tester) async {
    answer = (language, _) => state('working', language: language);
    final subtitles = track();
    subtitles.pick('en');
    for (var i = 0; i < 100; i++) {
      await tester.pump(const Duration(seconds: 3));
    }
    expect((subtitles.working, asked.length > 50), (true, true));
    subtitles
      ..pick('fr')
      ..pick('es');
    asked.clear();
    await tester.pump(const Duration(seconds: 10));
    expect(asked.toSet(), {'es'});
    subtitles.pick(null);
    asked.clear();
    await tester.pump(const Duration(seconds: 10));
    expect(asked, isEmpty);
    expect(subtitles.at(Duration.zero), '');
    subtitles.pick('en');
    await tester.pump();
    subtitles.dispose();
    asked.clear();
    await tester.pump(const Duration(seconds: 30));
    expect(asked, isEmpty);
  });
}
