import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// Phone features handled by MainActivity.kt: links shared into the app, the share sheet,
/// opening links, keeping the screen awake while cooking, and the Instagram / TikTok / Facebook sign-in pages.
class Native {
  Native._();

  static const _channel = MethodChannel('dishstash/native');
  static final _shares = StreamController<String>.broadcast();
  static final _heard = StreamController<String>.broadcast();
  static final _voiceStopped = StreamController<String>.broadcast();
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
          _heard.add(said);
        case 'voiceStopped':
          _voiceStopped.add(said);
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
  static Stream<String> get heard {
    _listen();
    return _heard.stream;
  }

  /// Listening ended by itself, and why: "language", "permission" or "error".
  static Stream<String> get voiceStopped {
    _listen();
    return _voiceStopped.stream;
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

  /// Asks to use the microphone. False when the person said no, or this phone can't recognise speech.
  static Future<bool> mayListen() async => await _ask<bool>('mayListen') ?? false;

  /// Reads [text] aloud and comes back when it's finished: "done", or "no-voice" when the phone has no voice for
  /// [language] ("en", "fa"…).
  static Future<String> speak(String text, String language) async =>
      await _ask<String>('speak', {'text': text, 'language': language}) ?? 'no-voice';

  /// Plays a step read by the server's AI and comes back when it's finished: "done", "stopped", or "error".
  static Future<String> play(Uint8List sound) async => await _ask<String>('play', {'sound': sound}) ?? 'error';

  static Future<void> listen(String language) => _ask<void>('listen', {'language': language});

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

  static Future<void> keepScreenOn(bool on) async {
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
