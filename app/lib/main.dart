import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';

import 'api/api.dart';
import 'native.dart';
import 'screens/connect_screen.dart';
import 'screens/home_shell.dart';
import 'screens/new_password_screen.dart';
import 'state/app_state.dart';
import 'theme.dart';
import 'util/app_log.dart';
import 'util/cook_timers.dart';
import 'util/network_watch.dart';

final navigatorKey = GlobalKey<NavigatorState>();
final messengerKey = GlobalKey<ScaffoldMessengerState>();

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  LicenseRegistry.addLicense(() async* {
    for (final (name, file) in const [
      ('Plus Jakarta Sans font', 'PlusJakartaSans'),
      ('Bricolage Grotesque font', 'BricolageGrotesque'),
      ('Vazirmatn font', 'Vazirmatn'),
    ]) {
      final text = await rootBundle.loadString('assets/fonts/$file-OFL.txt');
      yield LicenseEntryWithLineBreaks([name], text);
    }
    final emoji = await rootBundle.loadString('assets/ingredients/LICENSE-fluentui-emoji.txt');
    yield LicenseEntryWithLineBreaks(const ['Fluent Emoji pictures (Microsoft)'], emoji);
  });
  FlutterError.onError = (details) {
    FlutterError.presentError(details);
    AppLog.error(details.exceptionAsString(), details.stack, 'crash');
  };
  PlatformDispatcher.instance.onError = (error, stack) {
    AppLog.error(error, stack, 'crash');
    return false;
  };
  final state = AppState();
  runApp(DishstashApp(state: state));
  unawaited(_start(state));
}

Future<void> _start(AppState state) async {
  Native.shares.listen(state.receive); // from the first moment, so nothing shared while the app starts is missed
  await AppLog.load();
  Api.deviceName = await Native.deviceName() ?? '';
  final android = await Native.androidVersion() ?? '';
  Native.android = int.tryParse(android.split('.').first) ?? 0;
  final view = PlatformDispatcher.instance;
  AppLog.fact('Phone', [if (Api.deviceName.isNotEmpty) Api.deviceName, if (android.isNotEmpty) 'Android $android', 'language ${view.locale.toLanguageTag()}'].join(', '));
  AppLog.info('Dishstash $appVersion started', details: AppLog.facts.value['Phone'] ?? '');
  NetworkWatch.start();
  unawaited(CookTimers.instance.load());
  final first = await Native.takeShare();
  if (first != null && first.trim().isNotEmpty && state.pendingIncoming == null) state.receive(first);
  await state.load();
}

class DishstashApp extends StatelessWidget {
  const DishstashApp({super.key, required this.state});

  final AppState state;

  @override
  Widget build(BuildContext context) {
    return AppScope(
      state: state,
      child: MaterialApp(
        title: 'Dishstash',
        debugShowCheckedModeBanner: false,
        navigatorKey: navigatorKey,
        scaffoldMessengerKey: messengerKey,
        theme: buildTheme(Brightness.light),
        darkTheme: buildTheme(Brightness.dark),
        home: const _Root(),
      ),
    );
  }
}

class _Root extends StatelessWidget {
  const _Root();

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    if (!state.ready) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }
    if (!state.signedIn) return const ConnectScreen();
    if (state.user!.mustChangePassword) return const NewPasswordScreen();
    return const HomeShell();
  }
}
