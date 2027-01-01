import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:dishstash/api/api.dart';
import 'package:dishstash/api/models.dart';
import 'package:dishstash/native.dart';
import 'package:dishstash/screens/incoming.dart';
import 'package:dishstash/state/app_state.dart';
import 'package:dishstash/util/app_log.dart';
import 'package:dishstash/util/kept.dart';
import 'package:dishstash/util/kept_image.dart';
import 'package:dishstash/util/step_voice.dart';
import 'package:dishstash/widgets/common.dart';
import 'package:dishstash/widgets/people_sheet.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// What the audit of 28 December 2026 found in the app, each as it could go wrong.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  /// What the app asked of the phone.
  final asked = <String>[];
  setUp(() {
    asked.clear();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(const MethodChannel('dishstash/native'), (call) async {
      asked.add('${call.method}${call.method == 'keepScreenOn' ? ' ${(call.arguments as Map)['on']}' : ''}');
      return null;
    });
  });

  test('a link with a path in its code is no link', () {
    expect(IncomingLink.parse('dishstash://join/..%2F..%2Frecipes%3Fa%3D1'), isNull);
    expect(IncomingLink.parse('dishstash://shared/a%2Fb%2Fc%2Fd'), isNull);
    expect(IncomingLink.parse('dishstash://open/recipe/12')!.code, 'recipe/12');
    expect([for (final bad in ['open/recipe/../1', 'open/settings', 'open/', 'open/recipe/x']) IncomingLink.parse('dishstash://$bad')], everyElement(isNull));
    final link = IncomingLink.parse('dishstash://shared/abc_123-XYZ?server=https%3A%2F%2Frecipes.example.com')!;
    expect((link.kind, link.code, link.server), ('shared', 'abc_123-XYZ', 'https://recipes.example.com'));
  });

  test("a hotel's sign-in page doesn't keep the app from opening", () async {
    SharedPreferences.setMockInitialValues({
      'server': 'https://recipes.example.com',
      'token': 'secret-token',
      'user': jsonEncode({'id': 1, 'username': 'sam', 'display_name': 'Sam', 'is_admin': true}),
    });
    final state = AppState()..httpClient = MockClient((_) async => http.Response('<html>Sign in to the Wi-Fi</html>', 200, headers: {'content-type': 'text/html'}));
    await state.load();
    expect(state.ready, isTrue);
    expect(state.signedIn, isTrue, reason: 'still signed in, with the copy on this phone');
    await expectLater(state.api.get('/api/auth/status'), throwsA(isA<ApiException>().having((e) => e.unreachable, 'counts as no answer', isTrue)));
  });

  test('a damaged account on the phone, or letters that are none, are survived too', () async {
    SharedPreferences.setMockInitialValues({'server': 'https://recipes.example.com', 'token': 'secret-token', 'user': '[1, 2]'});
    final state = AppState()..httpClient = MockClient((_) async => http.Response.bytes([0xff, 0xfe, 0x41], 500));
    await state.load();
    expect(state.ready, isTrue);
  });

  test('signing out forgets the social sign-ins on this phone', () async {
    SharedPreferences.setMockInitialValues({});
    final state = AppState()..httpClient = MockClient((_) async => http.Response('{}', 200));
    await state.signOut();
    expect(asked, contains('forgetSignIns'));
  });

  test('nothing that was still being written comes back after signing out', () async {
    final folder = await Directory.systemTemp.createTemp('kept_wipe');
    final kept = Kept()..directory = Directory('${folder.path}/kept');
    for (var i = 0; i < 5; i++) {
      kept.keepRecipes([for (var n = 0; n < 200; n++) {'id': n, 'title': 'Recipe $n ' * 50, 'tag': 't$i'}]);
      await Future<void>.delayed(const Duration(milliseconds: 401));
    }
    await kept.clear();
    await Future<void>.delayed(const Duration(milliseconds: 700));
    expect(await kept.directory!.exists(), isFalse);
    await folder.delete(recursive: true);
  });

  test("an answer that comes after signing out isn't kept", () async {
    final kept = Kept();
    final late = Completer<http.Response>();
    final api = Api('https://recipes.example.com', 'x', kept: kept, client: MockClient((_) => late.future));
    final answer = api.get('/api/recipes');
    await kept.clear();
    late.complete(http.Response('[]', 200));
    await answer;
    expect(kept.answer('/api/recipes', null), isNull);
  });

  test("the week's plan opens without a connection, and old weeks go", () {
    final kept = Kept();
    for (final day in ['2026-11-30', '2026-12-07', '2026-12-14', '2026-12-21', '2026-12-28']) {
      kept.remember('/api/plan', {'start': day, 'days': '7'}, {'start': day, 'entries': <Object>[]});
    }
    expect((kept.answer('/api/plan', {'start': '2026-12-28', 'days': '7'}) as Map)['start'], '2026-12-28');
    expect(kept.answer('/api/plan', {'start': '2026-11-30', 'days': '7'}), isNull);
    expect(kept.answer('/api/plan', {'start': '2027-01-04', 'days': '7'}), isNull);
  });

  test("photos of two servers aren't mixed up", () {
    const one = KeptImage('https://a.example.com/images/x.jpg?t=1');
    expect(one, const KeptImage('https://a.example.com/images/x.jpg?t=2'));
    expect(one, isNot(const KeptImage('https://b.example.com/images/x.jpg?t=1')));
  });

  test('addresses of the newer kind, and no plain http from the internet', () {
    expect(Api.normalizeServer('[2001:db8::1]:8484'), 'https://[2001:db8::1]:8484');
    expect(Api.normalizeServer('2001:db8::1'), 'https://[2001:db8::1]');
    expect(Api.normalizeServer('[fd00::5]:8484'), 'http://[fd00::5]:8484');
    expect(Api.normalizeServer('192.168.1.20:8484'), 'http://192.168.1.20:8484');
    final api = Api('https://recipes.example.com', 'x');
    expect(api.imageUrl('/images/a.jpg'), 'https://recipes.example.com/images/a.jpg');
    expect(api.imageUrl('http://evil.example/a.jpg'), '');
    expect(api.imageUrl('https://cloud.example/a.jpg'), 'https://cloud.example/a.jpg');
    expect(api.imageUrl('http://192.168.1.20/a.jpg'), 'http://192.168.1.20/a.jpg');
  });

  test('closing a video while cooking leaves the screen on', () async {
    await Native.keepScreenOn(true); // cooking
    await Native.keepScreenOn(true); // the video
    await Native.keepScreenOn(false);
    expect(asked, ['keepScreenOn true']);
    await Native.keepScreenOn(false);
    expect(asked, ['keepScreenOn true', 'keepScreenOn false']);
  });

  test('links that let anyone in are hidden in the log', () async {
    SharedPreferences.setMockInitialValues({});
    await AppLog.clear();
    AppLog.warning('GET https://recipes.example.com/images/a.jpg?t=SIGNED12345 failed, /s/abcdefghijklmn too');
    final text = AppLog.lines.single.message;
    expect(text, isNot(contains('SIGNED12345')));
    expect(text, isNot(contains('abcdefghijklmn')));
    expect(text, contains('/images/a.jpg?t=[hidden]'));
  });

  group('the AI voice', () {
    const none = 'No AI with a voice is switched on. ChatGPT and Google Gemini have one.';

    /// A server that gives these answers, one after the other; its calls are counted.
    (Api, List<int>) server(List<http.Response> answers) {
      final calls = <int>[];
      return (
        Api('https://recipes.example.com', 'x', client: MockClient((_) async {
          calls.add(1);
          return answers[calls.length - 1];
        })),
        calls,
      );
    }

    http.Response busy(String why, [int status = 503]) => http.Response(jsonEncode({'detail': why}), status);
    final sound = http.Response.bytes([0x49, 0x44, 0x33], 200, headers: {'content-type': 'audio/mpeg'});

    test('comes back after it failed once', () async {
      for (final failed in [busy('the reading timed out'), busy("Today's AI limit (3) is used up.", 429), busy('oops', 500)]) {
        final (api, calls) = server([failed, sound]);
        final voice = StepVoice(api, 1, 'en', rest: Duration.zero);
        expect(await voice.fetch('Step 1'), isNull);
        await Future<void>.delayed(Duration.zero);
        expect(await voice.fetch('Step 2'), [0x49, 0x44, 0x33]);
        expect(calls.length, 2);
      }
    });

    test("isn't waited for at every step while it's down", () async {
      final (api, calls) = server([sound, busy('the reading timed out')]);
      final voice = StepVoice(api, 1, 'en');
      expect(await voice.fetch('Step 1'), isNotNull);
      expect(await voice.fetch('Step 2'), isNull);
      expect(await voice.fetch('Step 3'), isNull);
      expect(await voice.fetch('Step 1'), isNotNull, reason: 'what is there is still used');
      expect(calls.length, 2);
    });

    test("isn't asked for again when no AI has one", () async {
      final (api, calls) = server([busy(none)]);
      final voice = StepVoice(api, 1, 'en', rest: Duration.zero);
      expect(await voice.fetch('Step 1'), isNull);
      await Future<void>.delayed(Duration.zero);
      expect(await voice.fetch('Step 2'), isNull);
      expect(calls.length, 1);
    });
  });

  testWidgets('only the owner of a folder or a list can invite', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final state = AppState();
    final people = [
      Person(id: 1, displayName: 'Sam', username: 'sam', isOwner: true),
      Person(id: 2, displayName: 'Alex', username: 'alex', isOwner: false),
    ];
    for (final owner in [true, false]) {
      await tester.pumpWidget(AppScope(
        state: state,
        child: MaterialApp(
          home: Builder(
            builder: (context) => TextButton(
              onPressed: () => showPeople(context, path: '/api/lists/1', name: 'Groceries', what: 'list', people: people, isOwner: owner),
              child: const Text('Open'),
            ),
          ),
        ),
      ));
      await tester.tap(find.text('Open'));
      await tester.pumpAndSettle();
      expect(find.text('Invite someone'), owner ? findsOneWidget : findsNothing);
      expect(find.text('Only the owner can invite people.'), owner ? findsNothing : findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    }
  });

  testWidgets('a password is typed as dots, and shown when asked', (tester) async {
    String? typed;
    await tester.pumpWidget(MaterialApp(
      home: Builder(
        builder: (context) => TextButton(
          onPressed: () async => typed = await askText(context, title: 'New password', action: 'Change', secret: true),
          child: const Text('Open'),
        ),
      ),
    ));
    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();
    TextField field() => tester.widget<TextField>(find.byType(TextField));
    expect((field().obscureText, field().autocorrect, field().enableSuggestions), (true, false, false));
    await tester.enterText(find.byType(TextField), 'secret 12 ');
    await tester.tap(find.byTooltip('Show'));
    await tester.pump();
    expect(field().obscureText, isFalse);
    await tester.tap(find.text('Change'));
    await tester.pumpAndSettle();
    expect(typed, 'secret 12 ');
  });
}
