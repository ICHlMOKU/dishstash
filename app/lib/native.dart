import 'dart:async';

import 'package:flutter/services.dart';

/// Phone features handled by MainActivity.kt: links shared into the app, the share sheet,
/// opening links, keeping the screen awake while cooking, and the Instagram / TikTok / Facebook sign-in pages.
class Native {
  Native._();

  static const _channel = MethodChannel('dishstash/native');
  static final _shares = StreamController<String>.broadcast();
  static bool _listening = false;

  /// Text or links shared to Dishstash while it is already open.
  static Stream<String> get shares {
    if (!_listening) {
      _listening = true;
      _channel.setMethodCallHandler((call) async {
        if (call.method == 'shared' && call.arguments is String) {
          _shares.add(call.arguments as String);
        }
        return null;
      });
    }
    return _shares.stream;
  }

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
