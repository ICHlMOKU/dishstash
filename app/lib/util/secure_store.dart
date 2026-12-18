import 'package:flutter/services.dart';

/// The server sign-in, kept encrypted with a key in Android Keystore (see SecureStore.kt), not in the app's
/// ordinary settings file. Where there is no Android (tests), it is kept in memory only.
class SecureStore {
  static const _channel = MethodChannel('dishstash/native');
  static final Map<String, String> _memory = {};

  static Future<String?> read(String key) async {
    try {
      return await _channel.invokeMethod<String>('secureGet', {'key': key});
    } on MissingPluginException {
      return _memory[key];
    } on PlatformException {
      return null;
    }
  }

  static Future<void> write(String key, String value) async {
    try {
      await _channel.invokeMethod<void>('secureSet', {'key': key, 'value': value});
    } on MissingPluginException {
      _memory[key] = value;
    }
  }

  static Future<void> delete(String key) async {
    try {
      await _channel.invokeMethod<void>('secureDelete', {'key': key});
    } on MissingPluginException {
      _memory.remove(key);
    }
  }
}
