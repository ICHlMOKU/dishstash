/// Whether the steps being cooked are also shown as a message, which Android brings to a watch with its buttons.
library;

import 'package:shared_preferences/shared_preferences.dart';

import '../native.dart';
import 'app_log.dart';

class Wrist {
  Wrist._();

  static const _key = 'steps_on_watch';
  static const _asked = 'steps_asked';

  /// On unless it was switched off. It only shows when the phone lets Dishstash send messages.
  static Future<bool> wanted() async => (await SharedPreferences.getInstance()).getBool(_key) ?? true;

  static Future<bool> ready() async => await wanted() && await Native.notificationsOn();

  /// When somebody starts cooking: asks once whether Dishstash may show messages, and says in the log how it stands.
  static Future<void> start() async {
    if (!await wanted()) return;
    var on = await Native.notificationsOn();
    final prefs = await SharedPreferences.getInstance();
    if (!on && !(prefs.getBool(_asked) ?? false)) {
      await prefs.setBool(_asked, true);
      on = await Native.mayNotify();
    }
    AppLog.info(on ? 'Cooking steps go to the notifications, and from there to a watch' : "No cooking steps on a watch: Dishstash may not show notifications");
  }

  /// False when it was switched on but the phone doesn't allow messages.
  static Future<bool> want(bool on) async {
    if (on && !await Native.mayNotify()) return false;
    await (await SharedPreferences.getInstance()).setBool(_key, on);
    AppLog.info('Cooking steps on the watch: ${on ? 'on' : 'off'}');
    return true;
  }
}
