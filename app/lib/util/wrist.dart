/// Whether the steps being cooked are also shown as a message, which Android brings to a watch with its buttons.
library;

import 'package:shared_preferences/shared_preferences.dart';

import '../native.dart';
import 'app_log.dart';

class Wrist {
  Wrist._();

  static const _key = 'steps_on_watch';

  /// On unless it was switched off. It only shows when the phone lets Dishstash send messages.
  static Future<bool> wanted() async => (await SharedPreferences.getInstance()).getBool(_key) ?? true;

  static Future<bool> ready() async => await wanted() && await Native.notificationsOn();

  /// False when it was switched on but the phone doesn't allow messages.
  static Future<bool> want(bool on) async {
    if (on && !await Native.mayNotify()) return false;
    await (await SharedPreferences.getInstance()).setBool(_key, on);
    AppLog.info('Cooking steps on the watch: ${on ? 'on' : 'off'}');
    return true;
  }
}
