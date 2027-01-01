import 'dart:async';
import 'dart:convert';

import 'package:flutter/services.dart';

/// Something the phone's speech recognition made out: its guesses, best first. [session] is which stretch of listening
/// it belongs to, and [finished] whether the person stopped talking (before that, the words can still change).
class Heard {
  const Heard(this.session, this.texts, {required this.finished});

  final int session;
  final List<String> texts;
  final bool finished;
}

/// Phone features handled by MainActivity.kt: links shared into the app, the share sheet, opening links, keeping the
/// screen awake while cooking, talking and listening, and the Instagram / TikTok / Facebook sign-in pages.
class Native {
  Native._();

  static const _channel = MethodChannel('dishstash/native');
  static final _shares = StreamController<String>.broadcast();
  static final _heard = StreamController<Heard>.broadcast();
  static final _voiceNotes = StreamController<String>.broadcast();
  static final _voiceStopped = StreamController<String>.broadcast();
  static final _updateStopped = StreamController<String>.broadcast();
  static final _steps = StreamController<String>.broadcast();
  static bool _listening = false;

  static void _listen() {
    if (_listening) return;
    _listening = true;
    _channel.setMethodCallHandler((call) async {
      final said = call.arguments;
      if (said is! String) return null;
      switch (call.method) {
        case 'shared':
          _shares.add(said);
        case 'heard':
          final heard = jsonDecode(said) as Map;
          _heard.add(Heard(
            (heard['session'] as num).toInt(),
            [for (final text in heard['texts'] as List) '$text'],
            finished: heard['final'] == true,
          ));
        case 'voiceNote':
          _voiceNotes.add(said);
        case 'voiceStopped':
          _voiceStopped.add(said);
        case 'cookStep':
          _steps.add(said);
        case 'updateStopped':
          _updateStopped.add(said);
      }
      return null;
    });
  }

  /// Text or links shared to Dishstash while it is already open.
  static Stream<String> get shares {
    _listen();
    return _shares.stream;
  }

  /// What the phone hears while [listen] is on.
  static Stream<Heard> get heard {
    _listen();
    return _heard.stream;
  }

  /// What the speech recognition ran into, for the log.
  static Stream<String> get voiceNotes {
    _listen();
    return _voiceNotes.stream;
  }

  /// Listening ended by itself, and why: "language", "permission" or "error".
  static Stream<String> get voiceStopped {
    _listen();
    return _voiceStopped.stream;
  }

  /// Installing an update ended without one, and why: "cancelled", "storage", "conflict", "blocked", or Android's own words.
  static Stream<String> get updateStopped {
    _listen();
    return _updateStopped.stream;
  }

  /// A button of the step being cooked, tapped on the phone or a watch: "next" or "timer".
  static Stream<String> get stepButtons {
    _listen();
    return _steps.stream;
  }

  static Future<T?> _ask<T>(String method, [Map<String, Object?>? arguments]) async {
    try {
      return await _channel.invokeMethod<T>(method, arguments);
    } on PlatformException {
      return null;
    } on MissingPluginException {
      return null; // not running on Android
    }
  }

  /// The app's private folder, where the copy for cooking without internet is kept.
  static Future<String?> filesFolder() => _ask<String>('filesFolder');

  /// Rings at [ends], also with the app closed. "ok"; "clock" when the phone's Clock app took it because this app
  /// may not show notifications; "none" when nothing could.
  static Future<String> startTimer(int id, String label, DateTime ends, Duration time) async =>
      await _ask<String>('startTimer', {
        'id': id, 'label': label, 'ends': ends.millisecondsSinceEpoch, 'seconds': time.inSeconds,
      }) ??
      'none';

  static Future<void> cancelTimer(int id) => _ask<void>('cancelTimer', {'id': id});

  /// Asks to show notifications. False when the person said no.
  static Future<bool> mayNotify() async => await _ask<bool>('mayNotify') ?? false;

  /// The evening reminders to set, instead of the ones there were: [{"at": milliseconds, "title", "body"}].
  static Future<void> setEvenings(String evenings) => _ask<void>('setEvenings', {'evenings': evenings});

  /// Shows the step being cooked as a message with buttons, which also gets to a watch. [timer] is what the second button
  /// says, or empty for none; [ends] when a running timer rings; [buzz] for a new step, as a watch shows nothing that comes silently.
  static Future<void> cookStep({required String title, required String text, required String next, String timer = '', DateTime? ends, bool buzz = false}) =>
      _ask<void>('cookStep', {'title': title, 'text': text, 'next': next, 'timer': timer, 'ends': ends?.millisecondsSinceEpoch ?? 0, 'buzz': buzz});

  static Future<void> cookDone() => _ask<void>('cookDone');

  /// Whether this phone lets an app offer its Home Screen widget, and offering it.
  static Future<bool> canAddWidget() async => await _ask<bool>('canAddWidget') ?? false;
  static Future<bool> addWidget() async => await _ask<bool>('addWidget') ?? false;

  /// Opens Android's print window for a page. False when this phone can't.
  static Future<bool> printPage(String title, String html, String server) async =>
      await _ask<bool>('printPage', {'title': title, 'html': html, 'server': server}) ?? false;

  /// Asks to use the microphone. False when the person said no, or this phone can't recognise speech.
  static Future<bool> mayListen() async => await _ask<bool>('mayListen') ?? false;

  /// Reads [text] aloud and comes back when it's finished: "done", or "no-voice" when the phone has no voice for
  /// [language] ("en", "fa"…).
  static Future<String> speak(String text, String language) async =>
      await _ask<String>('speak', {'text': text, 'language': language}) ?? 'no-voice';

  /// Plays a step read by the server's AI and comes back when it's finished: "done", "stopped", or "error".
  static Future<String> play(Uint8List sound) async => await _ask<String>('play', {'sound': sound}) ?? 'error';

  /// Listens until [hush]. [words] are the ones that mean something, which helps the phone make them out. [fresh]
  /// forgets what was said so far; otherwise listening that is already going goes on.
  static Future<void> listen(String language, {List<String> words = const [], bool fresh = false}) =>
      _ask<void>('listen', {'language': language, 'words': words, 'fresh': fresh});

  /// Stops talking, goes on listening.
  static Future<void> quiet() => _ask<void>('quiet');

  /// Whether the person allowed Dishstash to install apps, which updating itself needs.
  static Future<bool> mayInstall() async => await _ask<bool>('mayInstall') ?? false;

  /// Opens the phone's page where they allow it. False when the phone has none.
  static Future<bool> allowInstall() async => await _ask<bool>('allowInstall') ?? false;

  /// Hands a downloaded update to Android, which closes the app and puts the new one in its place. Why it couldn't, or ''.
  static Future<String> installUpdate(String path) async => await _ask<String>('installUpdate', {'path': path}) ?? 'this phone can\'t';

  /// The same, ten minutes after the app was left, unless it's opened again before.
  static Future<void> installLater(String path) => _ask<void>('installLater', {'path': path});

  /// Android wanted a tap for an update it was to do by itself.
  static Future<bool> updateNeedsTap() async => await _ask<bool>('updateNeedsTap') ?? false;

  /// Looks for a newer version a few times a day, also when the app is closed. Not any more with an empty [server].
  static Future<void> watchUpdates({required String server, required String mode, required bool admin}) =>
      _ask<void>('watchUpdates', {'server': server, 'mode': mode, 'admin': admin});

  /// The app was left with something open in it, such as a recipe being written.
  static Future<void> leftOpen(bool open) => _ask<void>('leftOpen', {'open': open});

  /// What looking for updates did while the app was closed, once.
  static Future<List<String>> takeUpdateNotes() async => [for (final note in await _ask<List<Object?>>('takeUpdateNotes') ?? const <Object?>[]) '$note'];

  /// Whether this app may show messages, without asking for it.
  static Future<bool> notificationsOn() async => await _ask<bool>('notificationsOn') ?? false;

  /// The phone's page where they are switched on.
  static Future<bool> notificationSettings() async => await _ask<bool>('notificationSettings') ?? false;

  static Future<String?> androidVersion() => _ask<String>('androidVersion');

  /// The number of it, set at start; 0 when the phone didn't say.
  static int android = 0;

  /// Stops talking and listening.
  static Future<void> hush() => _ask<void>('hush');

  /// The text or link that opened the app, if it was opened by a share. Returned once.
  static Future<String?> takeShare() async {
    try {
      return await _channel.invokeMethod<String>('takeShare');
    } on PlatformException {
      return null;
    } on MissingPluginException {
      return null;
    }
  }

  static Future<void> shareText(String text, {String? subject}) async {
    try {
      await _channel.invokeMethod<void>('shareText', {'text': text, 'subject': subject});
    } on PlatformException {
      // nothing to do: the share sheet couldn't open
    } on MissingPluginException {
      // not running on Android
    }
  }

  static Future<bool> openUrl(String url) async {
    try {
      return await _channel.invokeMethod<bool>('openUrl', {'url': url}) ?? false;
    } on PlatformException {
      return false;
    } on MissingPluginException {
      return false;
    }
  }

  static int _keepingOn = 0;

  /// Every screen that asked for it says so again when it closes: a video opened while cooking doesn't let the phone
  /// fall asleep when it is closed.
  static Future<void> keepScreenOn(bool on) async {
    final was = _keepingOn;
    _keepingOn = on ? was + 1 : (was > 0 ? was - 1 : 0);
    if ((was > 0) == (_keepingOn > 0)) return;
    try {
      await _channel.invokeMethod<void>('keepScreenOn', {'on': on});
    } on PlatformException {
      // ignore: screen will follow the phone's normal timeout
    } on MissingPluginException {
      // not running on Android
    }
  }

  /// Opens the site's own sign-in page ([platform] is 'instagram', 'tiktok' or 'facebook').
  /// Returns that site's cookies once the person has signed in, or null if they closed the page.
  static Future<String?> signIn(String platform) async {
    try {
      return await _channel.invokeMethod<String>('signIn', {'platform': platform});
    } on PlatformException {
      return null;
    } on MissingPluginException {
      return null;
    }
  }

  /// Forgets the Instagram, TikTok and Facebook sign-ins kept by the sign-in pages on this phone.
  /// This phone's maker and model, for Signed-in phones on the server.
  static Future<String?> deviceName() async {
    try {
      return await _channel.invokeMethod<String>('deviceName');
    } on MissingPluginException {
      return null;
    } on PlatformException {
      return null;
    }
  }

  static Future<void> forgetSignIns() async {
    try {
      await _channel.invokeMethod<void>('forgetSignIns');
    } on PlatformException {
      // nothing kept to forget
    } on MissingPluginException {
      // not running on Android
    }
  }
}
