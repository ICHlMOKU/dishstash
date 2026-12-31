import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/app_update.dart';
import '../widgets/update_card.dart';
import 'whats_new_screen.dart';

/// "Updates", in Settings and under About.
class UpdatesTile extends StatelessWidget {
  const UpdatesTile({super.key});

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: AppUpdate.instance,
      builder: (context, _) => ListTile(
        key: const ValueKey('updates'),
        leading: const Icon(Icons.system_update_outlined),
        title: const Text('Updates'),
        subtitle: Text(AppUpdate.instance.version.isEmpty
            ? 'Check for a new version, and choose how it installs'
            : 'Dishstash ${AppUpdate.instance.version} is ready'),
        onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const UpdatesScreen())),
      ),
    );
  }
}

/// Settings → Updates: which versions there are, looking for a new one, and what happens when there is.
class UpdatesScreen extends StatefulWidget {
  const UpdatesScreen({super.key, this.update});

  /// Another one than the app's own, for the tests.
  final AppUpdate? update;

  @override
  State<UpdatesScreen> createState() => _UpdatesScreenState();
}

class _UpdatesScreenState extends State<UpdatesScreen> with WidgetsBindingObserver {
  late final AppUpdate update = widget.update ?? AppUpdate.instance;
  bool _looking = false, _failed = false, _told = true, _mayInstall = true, _news = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    unawaited(_ask());
    WidgetsBinding.instance.addPostFrameCallback((_) => unawaited(_look()));
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) unawaited(_ask()); // back from the phone's settings
  }

  /// What the phone allows.
  Future<void> _ask() async {
    final told = await Native.notificationsOn(), may = await Native.mayInstall();
    final news = (await SharedPreferences.getInstance()).getBool(newsAfterUpdates) ?? true;
    if (mounted) {
      setState(() {
        _told = told;
        _mayInstall = may;
        _news = news;
      });
    }
  }

  Future<void> _look() async {
    if (_looking || !mounted) return;
    setState(() => _looking = true);
    final answered = await AppScope.read(context).lookForUpdate(tapped: true);
    if (mounted) {
      setState(() {
        _looking = false;
        _failed = !answered;
      });
    }
  }

  Future<void> _pick(UpdateMode mode) async {
    await update.setMode(mode);
    await Native.mayNotify(); // asks, the first time
    await _ask();
  }

  Future<void> _allowMessages() async {
    if (!await Native.mayNotify()) await Native.notificationSettings();
    await _ask();
  }

  Future<void> _setNews(bool on) async {
    setState(() => _news = on);
    await (await SharedPreferences.getInstance()).setBool(newsAfterUpdates, on);
  }

  String _status(AppState state) {
    if (_looking) return 'Looking…';
    if (_failed) return "Your server didn't answer. Try again.";
    if (update.version.isNotEmpty) return '${update.version} is ready';
    if (state.user?.isAdmin == true && state.serverUpdate.isNotEmpty) return 'Update your server first';
    return "You're up to date";
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final theme = Theme.of(context);
    final small = theme.textTheme.bodySmall;
    final admin = state.user?.isAdmin == true;
    return Scaffold(
      appBar: AppBar(title: Text('Updates', style: theme.textTheme.titleLarge)),
      body: ListenableBuilder(
        listenable: update,
        builder: (context, _) => ListView(
          padding: const EdgeInsets.only(bottom: 32),
          children: [
            Card(
              margin: const EdgeInsets.fromLTRB(16, 8, 16, 8),
              clipBehavior: Clip.antiAlias,
              child: Column(
                children: [
                  _Version('This phone', update.current),
                  _Version('Your server', update.onServer.isEmpty ? '…' : update.onServer),
                  if (admin && state.serverUpdate.isNotEmpty) _Version('Newest', state.serverUpdate),
                  ListTile(
                    key: const ValueKey('check-for-updates'),
                    title: const Text('Check for updates'),
                    subtitle: Text(_status(state)),
                    trailing: _looking
                        ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
                        : const Icon(Icons.refresh_rounded),
                    onTap: _looking ? null : _look,
                  ),
                ],
              ),
            ),
            UpdateCard(always: true, update: update),
            if (admin && state.serverUpdate.isNotEmpty)
              _Note('Dishstash ${state.serverUpdate} is out. Update Dishstash on your server, for example under Docker in Unraid; the phones follow after that.')
            else if (admin && state.serverUpdateSoon.isNotEmpty)
              _Note('Dishstash ${state.serverUpdateSoon} just came out. In about half an hour your server can have it too.'),
            const _Heading('When your server has a new version'),
            for (final mode in UpdateMode.values)
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
                child: Material(
                  color: mode == update.mode ? theme.colorScheme.primaryContainer : theme.colorScheme.surfaceContainerLow,
                  borderRadius: BorderRadius.circular(18),
                  clipBehavior: Clip.antiAlias,
                  child: MergeSemantics(
                    child: Semantics(
                      inMutuallyExclusiveGroup: true,
                      checked: mode == update.mode,
                      child: ListTile(
                        key: ValueKey('update-mode-${mode.name}'),
                        leading: Icon(switch (mode) {
                          UpdateMode.tell => Icons.notifications_outlined,
                          UpdateMode.download => Icons.download_outlined,
                          UpdateMode.install => Icons.autorenew_rounded,
                        }),
                        title: Text(mode.label),
                        subtitle: Text(mode.detail),
                        trailing: Icon(mode == update.mode ? Icons.radio_button_checked : Icons.radio_button_off),
                        onTap: () => _pick(mode),
                      ),
                    ),
                  ),
                ),
              ),
            if (update.mode == UpdateMode.install && !_mayInstall)
              _Ask(
                key: const ValueKey('allow-install'),
                text: 'Android has to allow it once: switch on "Allow from this source" for Dishstash.',
                button: 'Open that page',
                onTap: Native.allowInstall,
              ),
            if (!_told)
              _Ask(
                key: const ValueKey('allow-messages'),
                text: "Notifications are off for Dishstash, so it can't tell you.",
                button: 'Turn on',
                onTap: _allowMessages,
              ),
            const SizedBox(height: 12),
            SwitchListTile(
              key: const ValueKey('update-checks'),
              contentPadding: const EdgeInsets.symmetric(horizontal: 20),
              title: const Text('Check automatically'),
              subtitle: const Text('A few times a day, also when Dishstash is closed. It asks your own server.'),
              value: update.checks,
              onChanged: update.setChecks,
            ),
            SwitchListTile(
              key: const ValueKey('update-news'),
              contentPadding: const EdgeInsets.symmetric(horizontal: 20),
              title: const Text("Show what's new after an update"),
              value: _news,
              onChanged: _setNews,
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 0),
              child: Text('The app follows your server and never gets ahead of it, so the server is always updated first.', style: small),
            ),
          ],
        ),
      ),
    );
  }
}

class _Version extends StatelessWidget {
  const _Version(this.name, this.version);

  final String name, version;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 2),
      child: Row(
        children: [
          Expanded(child: Text(name, style: theme.textTheme.bodyLarge)),
          Text(version, style: theme.textTheme.titleMedium),
        ],
      ),
    );
  }
}

class _Note extends StatelessWidget {
  const _Note(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 4, 20, 4),
        child: Text(text, style: Theme.of(context).textTheme.bodyMedium),
      );
}

class _Ask extends StatelessWidget {
  const _Ask({super.key, required this.text, required this.button, required this.onTap});

  final String text, button;
  final Future<void> Function() onTap;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 8, 12, 0),
        child: Row(
          children: [
            Expanded(child: Text(text, style: Theme.of(context).textTheme.bodyMedium)),
            const SizedBox(width: 8),
            TextButton(onPressed: () => unawaited(onTap()), child: Text(button)),
          ],
        ),
      );
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 6),
        child: Text(text, style: Theme.of(context).textTheme.titleMedium?.copyWith(color: Palette.saffron)),
      );
}
