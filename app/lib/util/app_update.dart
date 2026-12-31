/// The app updates itself, to the version its server has and never to a newer one: so the server is always updated first.
///
/// It comes from Dishstash's own page on GitHub. The server only says a number; Android checks that what was downloaded is this
/// same app, signed with the same key.
library;

import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../native.dart';
import 'app_log.dart';
import 'cook_timers.dart';
import 'network_watch.dart';

/// [one] is a later version than [other]: "1.10.0" is later than "1.9.2". Never for something that isn't a version ("dev").
bool isNewer(String one, String other) {
  List<int>? numbers(String version) {
    final found = RegExp(r'^(\d{1,6})\.(\d{1,6})\.(\d{1,6})$').firstMatch(version);
    return found == null ? null : [for (var i = 1; i <= 3; i++) int.parse(found.group(i)!)];
  }

  final a = numbers(one), b = numbers(other);
  if (a == null || b == null) return false;
  for (var i = 0; i < 3; i++) {
    if (a[i] != b[i]) return a[i] > b[i];
  }
  return false;
}

enum UpdateStep { none, ready, loading, allow, installing }

class AppUpdate extends ChangeNotifier {
  AppUpdate({this.current = appVersion, http.Client? client}) : _client = client ?? http.Client() {
    Native.updateStopped.listen(_stopped);
  }

  static final instance = AppUpdate();

  static const _byItself = 'update_by_itself', _hidden = 'update_hidden';

  final String current;
  final http.Client _client;

  /// The version the server has, when it's newer than this app; or ''.
  String version = '';
  UpdateStep step = UpdateStep.none;

  /// How much is downloaded, from 0 to 1.
  double progress = 0;

  /// Why it didn't work, to show; or ''.
  String problem = '';

  /// From now on without asking: it's downloaded on Wi-Fi and installed when the app isn't used.
  bool byItself = false;

  /// "Not now" was tapped for this version. It's still under Settings → About.
  bool hidden = false;

  String get url => 'https://github.com/ICHlMOKU/dishstash/releases/download/v$version/Dishstash-$version.apk';

  /// What the server says it is: "1.41.0-5befcb6".
  Future<void> serverHas(String said) async {
    final its = said.split('-').first;
    final prefs = await SharedPreferences.getInstance();
    byItself = prefs.getBool(_byItself) ?? false;
    if (!isNewer(its, current)) {
      if (version.isNotEmpty) {
        version = '';
        step = UpdateStep.none;
      }
      notifyListeners();
      return;
    }
    if (its != version) {
      if (step == UpdateStep.loading || step == UpdateStep.installing) return; // the next look finds the newer one
      version = its;
      step = UpdateStep.ready;
      problem = '';
      AppLog.info('The server has Dishstash $its, this app is $current');
    }
    hidden = prefs.getString(_hidden) == version;
    notifyListeners();
    if (byItself && step == UpdateStep.ready && NetworkWatch.onWifi && await Native.mayInstall() && await _downloaded() == null) {
      await _download(quiet: true);
    }
  }

  Future<void> setByItself(bool on) async {
    byItself = on;
    notifyListeners();
    await (await SharedPreferences.getInstance()).setBool(_byItself, on);
    AppLog.info(on ? 'Updates install by themselves from now on' : 'Updates wait for a tap from now on');
  }

  Future<void> hide() async {
    hidden = true;
    notifyListeners();
    await (await SharedPreferences.getInstance()).setString(_hidden, version);
  }

  /// Somebody tapped Update.
  Future<void> start() async {
    if (version.isEmpty || step == UpdateStep.loading || step == UpdateStep.installing) return;
    problem = '';
    if (!await Native.mayInstall()) {
      if (step == UpdateStep.allow && !await Native.allowInstall()) {
        _fail("This phone has no page to allow it. Download the update from Dishstash's page on GitHub.");
        return;
      }
      step = UpdateStep.allow; // said first, opened with the next tap
      notifyListeners();
      return;
    }
    var file = await _downloaded();
    if (file == null) {
      if (!await _download()) return;
      file = await _downloaded();
      if (file == null) return;
    }
    step = UpdateStep.installing;
    notifyListeners();
    AppLog.info('Installing Dishstash $version');
    final wrong = await Native.installUpdate(file.path);
    if (wrong.isNotEmpty) _fail("The phone couldn't install it: $wrong");
  }

  /// Coming back from the phone's settings: it goes on by itself when it's allowed now.
  Future<void> cameBack() async {
    if (step == UpdateStep.allow && await Native.mayInstall()) await start();
  }

  /// The app was left with nothing open in it. Installs in a while, when that was picked and nothing is going on.
  Future<void> left() async {
    if (!byItself || version.isEmpty || step != UpdateStep.ready || CookTimers.instance.timers.any((timer) => !timer.done)) return;
    final file = await _downloaded();
    if (file == null || !await Native.mayInstall() || await Native.updateNeedsTap()) return;
    AppLog.info('Dishstash $version installs in ten minutes, unless the app is opened again');
    await Native.installLater(file.path);
  }

  Future<Directory?> _folder() async {
    final folder = await Native.filesFolder();
    return folder == null ? null : Directory('$folder/update');
  }

  Future<File?> _downloaded() async {
    final folder = await _folder();
    if (folder == null || version.isEmpty) return null;
    final file = File('${folder.path}/Dishstash-$version.apk');
    return await file.exists() ? file : null;
  }

  Future<bool> _download({bool quiet = false}) async {
    final folder = await _folder();
    if (folder == null) return false;
    final part = File('${folder.path}/$version.part');
    step = UpdateStep.loading;
    progress = 0;
    notifyListeners();
    final clock = Stopwatch()..start();
    IOSink? out;
    try {
      if (await folder.exists()) await folder.delete(recursive: true); // an older one, or half of one
      await folder.create(recursive: true);
      final answer = await _client.send(http.Request('GET', Uri.parse(url))).timeout(const Duration(seconds: 40));
      if (answer.statusCode != 200) throw _Wrong(answer.statusCode == 404 ? "Version $version isn't on GitHub yet. Try again later." : 'GitHub answered with error ${answer.statusCode}. Try again later.');
      out = part.openWrite();
      final whole = answer.contentLength ?? 0;
      var got = 0;
      await for (final bytes in answer.stream.timeout(const Duration(seconds: 60))) {
        if (got == 0 && (bytes.length < 2 || bytes[0] != 0x50 || bytes[1] != 0x4B)) throw _Wrong("What came back isn't the app. Are you on a Wi-Fi with a sign-in page?");
        out.add(bytes);
        got += bytes.length;
        final now = whole > 0 ? got / whole : 0.0;
        if (now - progress >= 0.01) {
          progress = now;
          notifyListeners();
        }
      }
      await out.flush();
      await out.close();
      out = null;
      if (got == 0 || (whole > 0 && got != whole)) throw _Wrong('The download broke off. Try again.');
      await part.rename('${folder.path}/Dishstash-$version.apk');
      AppLog.info('Downloaded Dishstash $version', details: '${(got / 1024 / 1024).toStringAsFixed(1)} MB in ${clock.elapsed.inSeconds} s');
      step = UpdateStep.ready;
      notifyListeners();
      return true;
    } catch (e) {
      try {
        await out?.close();
        if (await part.exists()) await part.delete();
      } on FileSystemException {
        // it goes with the next try
      }
      AppLog.warning("Couldn't download Dishstash $version: $e", details: url);
      if (quiet) {
        step = UpdateStep.ready;
        notifyListeners();
      } else {
        _fail(e is _Wrong
            ? e.message
            : e is FileSystemException
                ? "It couldn't be saved. Is the phone full?"
                : "Couldn't download it. Check your connection and try again.");
      }
      return false;
    }
  }

  void _stopped(String why) {
    if (step != UpdateStep.installing) return;
    if (why == 'cancelled') {
      AppLog.info('The update was cancelled');
      step = UpdateStep.ready;
      notifyListeners();
      return;
    }
    _fail(switch (why) {
      'storage' => 'The phone is too full to install it. Make some room and try again.',
      'conflict' => "Android won't put it over this app, because this one was signed with another key. Uninstall Dishstash and install the new one: everything is on your server.",
      'blocked' => 'Something on this phone, such as its security settings, blocks installing it.',
      _ => "Android couldn't install it: $why",
    });
  }

  void _fail(String why) {
    AppLog.warning('Update: $why');
    problem = why;
    step = UpdateStep.ready;
    notifyListeners();
  }
}

class _Wrong implements Exception {
  _Wrong(this.message);

  final String message;

  @override
  String toString() => message;
}
