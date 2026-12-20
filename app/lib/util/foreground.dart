/// Whether Dishstash is the app on screen.
///
/// The phone cuts the internet of an app that is behind another one (its own battery rules, or an adblocker or
/// VPN app that blocks apps in the background): every lookup then fails within milliseconds. The repeating checks
/// (the grocery list, imports, nutrition, the server log, a sign-in in the browser) ask the server only while this
/// is true, and look again as soon as the app is back.
library;

import 'package:flutter/widgets.dart';

bool get appInForeground {
  final state = WidgetsBinding.instance.lifecycleState;
  return state != AppLifecycleState.paused && state != AppLifecycleState.hidden;
}
