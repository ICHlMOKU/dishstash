import 'dart:io';

import 'package:dishstash/util/app_update.dart';
import 'package:dishstash/util/network_watch.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const native = MethodChannel('dishstash/native');
  late Directory folder;
  late List<String> asked;
  late bool allowed, needsTap;
  late Map<Object?, Object?> watched;
  final apk = [0x50, 0x4B, 3, 4, ...List.filled(5000, 7)];

  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    folder = await Directory.systemTemp.createTemp('update');
    asked = [];
    allowed = true;
    needsTap = false;
    NetworkWatch.onWifi = true;
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(native, (call) async {
      switch (call.method) {
        case 'filesFolder':
          return folder.path;
        case 'mayInstall':
          return allowed;
        case 'updateNeedsTap':
          return needsTap;
        case 'watchUpdates':
          watched = call.arguments as Map<Object?, Object?>;
          return null;
        case 'takeUpdateNotes':
          return ['1 Jan 03:10: Looked for an update: the server has 1.41.0, this app is 1.41.0'];
        case 'allowInstall':
          asked.add('allow');
          return true;
        case 'installUpdate' || 'installLater':
          asked.add('${call.method} ${(call.arguments as Map)['path'].toString().split('/').last}');
          return call.method == 'installUpdate' ? '' : null;
      }
      return null;
    });
  });
  tearDown(() async {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(native, null);
    await folder.delete(recursive: true);
  });

  AppUpdate app(List<Object> answers, [List<String>? urls]) => AppUpdate(
        current: '1.41.0',
        client: MockClient((request) async {
          urls?.add('${request.url}');
          final next = answers.removeAt(0);
          return next is http.Response ? next : throw next;
        }),
      );
  http.Response good() => http.Response.bytes(apk, 200);

  test('later versions', () {
    expect(isNewer('1.42.0', '1.41.0'), isTrue);
    expect(isNewer('1.10.0', '1.9.9'), isTrue);
    expect(isNewer('2.0.0', '1.99.99'), isTrue);
    for (final (one, other) in [('1.41.0', '1.41.0'), ('1.40.9', '1.41.0'), ('dev', '1.41.0'), ('1.42.0', 'dev'), ('', '1.0.0'), ('1.42', '1.41.0'), ('../../x', '1.0.0'), ('1.42.0/x', '1.0.0')]) {
      expect(isNewer(one, other), isFalse, reason: '$one $other');
    }
  });

  test('it takes the version the server has, whatever else there is, and nothing when the server is behind', () async {
    final urls = <String>[];
    final update = app([good()], urls);
    for (final said in ['1.41.0-abc', '1.39.0-abc', 'dev', '', '9.9.9/../evil']) {
      await update.serverHas(said);
      expect((update.version, update.step), ('', UpdateStep.none), reason: said);
    }
    await update.serverHas('1.42.0-5befcb6');
    expect((update.version, update.step), ('1.42.0', UpdateStep.ready));
    expect(urls, isEmpty, reason: 'nothing is fetched before a tap');
    await update.start();
    expect(urls, ['https://github.com/ICHlMOKU/dishstash/releases/download/v1.42.0/Dishstash-1.42.0.apk']);
    expect([asked.single, update.step], ['installUpdate Dishstash-1.42.0.apk', UpdateStep.installing]);
    expect(File('${folder.path}/update/Dishstash-1.42.0.apk').readAsBytesSync(), apk);
  });

  test('it asks to be allowed once, says so first, and goes on when that was done', () async {
    allowed = false;
    final update = app([good()]);
    await update.serverHas('1.42.0');
    await update.start();
    expect([asked.length, update.step], [0, UpdateStep.allow]);
    await update.start();
    expect(asked, ['allow']);
    await update.cameBack();
    expect(update.step, UpdateStep.allow, reason: 'not switched on');
    allowed = true;
    await update.cameBack();
    expect(asked, ['allow', 'installUpdate Dishstash-1.42.0.apk']);
  });

  test("what isn't the app is thrown away, and it can be tried again", () async {
    final update = app([
      http.Response('gone', 404),
      http.Response('<html>Sign in to this Wi-Fi</html>', 200),
      http.Response('', 200),
      const SocketException('no'),
      good(),
    ]);
    await update.serverHas('1.42.0');
    for (final why in ["isn't on GitHub yet", "isn't the app", 'broke off', 'Check your connection']) {
      await update.start();
      expect(update.problem, contains(why));
      expect(update.step, UpdateStep.ready);
      expect(Directory('${folder.path}/update').listSync(), isEmpty, reason: why);
    }
    expect(asked, isEmpty);
    await update.start();
    expect([update.problem, asked.single], ['', 'installUpdate Dishstash-1.42.0.apk']);
  });

  test('by itself: only when that was picked, on Wi-Fi, allowed, and after the app was left', () async {
    final urls = <String>[];
    final update = app([good(), good()], urls);
    await update.serverHas('1.42.0');
    await update.left();
    expect([...urls, ...asked], isEmpty, reason: 'not picked');
    NetworkWatch.onWifi = false;
    await update.setMode(UpdateMode.install);
    expect(watched['mode'], 'install');
    await update.serverHas('1.42.0');
    expect(urls, isEmpty, reason: 'no Wi-Fi');
    NetworkWatch.onWifi = true;
    allowed = false;
    await update.serverHas('1.42.0');
    expect(urls, isEmpty, reason: 'not allowed yet');
    allowed = true;
    await update.serverHas('1.42.0');
    await update.serverHas('1.42.0');
    expect([urls.length, asked.length], [1, 0], reason: 'fetched once, and not installed under your hands');
    needsTap = true;
    await update.left();
    expect(asked, isEmpty, reason: 'this phone wants a tap');
    needsTap = false;
    await update.left();
    expect(asked, ['installLater Dishstash-1.42.0.apk']);
    // a newer one takes its place, and the choice is still there after a restart
    final after = app([good()], urls);
    await after.serverHas('1.43.0');
    expect(after.mode, UpdateMode.install);
    expect(urls.last, contains('1.43.0'));
    expect(Directory('${folder.path}/update').listSync().map((file) => file.path.split('/').last), ['Dishstash-1.43.0.apk']);
  });

  test('downloaded first, then a tap; and the switch of 1.41 still counts', () async {
    final urls = <String>[];
    final update = app([good()], urls);
    await update.watch('https://recipes.example.com', admin: true);
    expect(watched, {'server': 'https://recipes.example.com', 'mode': 'tell', 'admin': true});
    allowed = false; // only installing needs that
    await update.serverHas('1.42.0');
    expect([urls.length, update.downloaded], [0, false]);
    await update.setMode(UpdateMode.download);
    expect([urls.length, update.downloaded, asked.length], [1, true, 0]);
    await update.left();
    expect(asked, isEmpty, reason: 'it waits for the tap');
    await update.setChecks(false);
    expect(watched['server'], '');
    final again = app([]);
    await again.watch('https://recipes.example.com');
    expect([again.mode, again.checks, watched['server']], [UpdateMode.download, false, '']);
    SharedPreferences.setMockInitialValues({'update_by_itself': true});
    final before = app([]);
    await before.watch('https://recipes.example.com');
    expect(before.mode, UpdateMode.install);
  });

  test('when Android stops it, it says why', () async {
    Future<void> said(String why) => TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .handlePlatformMessage('dishstash/native', const StandardMethodCodec().encodeMethodCall(MethodCall('updateStopped', why)), (_) {});
    final update = app([good()]);
    await update.serverHas('1.42.0');
    for (final (why, words) in [('cancelled', ''), ('storage', 'too full'), ('conflict', 'another key'), ('blocked', 'blocks'), ('INSTALL_FAILED', 'INSTALL_FAILED')]) {
      await update.start();
      expect(update.step, UpdateStep.installing);
      await said(why);
      await Future<void>.delayed(Duration.zero);
      expect(update.step, UpdateStep.ready, reason: why);
      expect(update.problem, words.isEmpty ? '' : contains(words));
    }
  });
}
