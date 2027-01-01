import 'package:material_ui/material_ui.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/app_log.dart';
import '../util/evening.dart';
import '../util/units.dart';
import '../widgets/common.dart';
import '../widgets/evening_sheet.dart';
import '../widgets/pantry_sheet.dart';
import '../widgets/phone_tiles.dart';
import 'about_screen.dart';
import 'backups_screen.dart';
import 'guide_screen.dart';
import 'logs_screen.dart';
import 'my_storage_screen.dart';
import 'sessions_screen.dart';
import 'people_screen.dart';
import 'smart_import_screen.dart';
import 'storage_screen.dart';
import 'updates_screen.dart';
import 'usage_screen.dart';

/// Your account, the server, and (for the admin) smart import and people.
class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  Future<void> _rename(BuildContext context) async {
    final state = AppScope.read(context);
    final name = await askText(context, title: 'Your name', action: 'Save', initial: state.user?.displayName ?? '');
    if (name == null) return;
    try {
      await state.api.put('/api/me', {'display_name': name});
      await state.refreshStatus();
    } catch (e) {
      if (context.mounted) showError(context, e);
    }
  }

  Future<void> _password(BuildContext context) async {
    final state = AppScope.read(context);
    final current = await askText(context, title: 'Current password', action: 'Next', secret: true);
    if (current == null || !context.mounted) return;
    final next = await askText(context, title: 'New password', action: 'Change', hint: 'At least 6 characters', secret: true);
    if (next == null) return;
    try {
      await state.api.put('/api/me/password', {'current_password': current, 'new_password': next});
      if (context.mounted) showMessage(context, 'Password changed. Other phones signed in to your account are signed out.');
    } catch (e) {
      if (context.mounted) showError(context, e);
    }
  }

  /// Export: everything of yours in one file, downloaded by the phone's browser.
  Future<void> _export(BuildContext context) async {
    final state = AppScope.read(context);
    var videos = false;
    final go = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setDialog) => AlertDialog(
          title: const Text('Export my recipes'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('One file with all your recipes, their photos, your folders, grocery lists and settings. '
                  'Keep it somewhere safe; Import recipes loads it back, here or on another server.'),
              SwitchListTile(
                key: const ValueKey('export-videos'),
                contentPadding: EdgeInsets.zero,
                value: videos,
                onChanged: (value) => setDialog(() => videos = value),
                title: const Text('Include videos'),
                subtitle: const Text('Much bigger file'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('Download')),
          ],
        ),
      ),
    );
    if (go != true) return;
    try {
      final data = await state.api.post('/api/me/export', {'videos': videos}) as Map;
      await Native.openUrl(state.api.imageUrl(data['url'] as String));
      if (context.mounted) showMessage(context, 'Your browser is downloading the file. It works for 15 minutes.');
    } catch (e) {
      if (context.mounted) showError(context, e);
    }
  }

  /// Import: the browser page picks the file and sends it to the server.
  Future<void> _import(BuildContext context) async {
    final state = AppScope.read(context);
    try {
      final data = await state.api.post('/api/me/import') as Map;
      state.expectRecipes(); // looked for when the app is back on the screen
      await Native.openUrl(state.api.imageUrl(data['url'] as String));
      if (context.mounted) showMessage(context, 'Pick the file in the browser, then come back here.');
    } catch (e) {
      if (context.mounted) showError(context, e);
    }
  }

  Future<void> _chooseUnits(BuildContext context) async {
    final state = AppScope.read(context);
    final picked = await openSheet<Units>(
      context,
      (sheetContext) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final units in Units.values)
              SheetOption(
                key: ValueKey('units-${units.name}'),
                icon: units == state.units ? Icons.radio_button_checked : Icons.radio_button_unchecked,
                label: units.label,
                detail: units.detail,
                onTap: () => Navigator.pop(sheetContext, units),
              ),
            const SizedBox(height: 12),
          ],
        ),
      ),
    );
    if (picked != null) await state.setUnits(picked);
  }

  Future<void> _signOut(BuildContext context) async {
    final state = AppScope.read(context);
    final sure = await confirm(context, title: 'Sign out?', message: 'Your recipes stay on your server.', action: 'Sign out');
    if (!sure || !context.mounted) return;
    Navigator.of(context).popUntil((route) => route.isFirst);
    await state.signOut();
  }

  Future<void> _changeServer(BuildContext context) async {
    final state = AppScope.read(context);
    final sure = await confirm(
      context,
      title: 'Connect to a different server?',
      message: 'You will be signed out of ${state.server}.',
      action: 'Change server',
    );
    if (!sure || !context.mounted) return;
    Navigator.of(context).popUntil((route) => route.isFirst);
    await state.changeServer();
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final user = state.user;
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text('Settings', style: theme.textTheme.titleLarge)),
      body: ListView(
        padding: const EdgeInsets.only(bottom: 32),
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 16),
            child: Row(
              children: [
                Avatar(user?.displayName ?? '', size: 56),
                const SizedBox(width: 16),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(user?.displayName ?? '', style: theme.textTheme.titleLarge),
                      Text('@${user?.username ?? ''}${user?.isAdmin == true ? '  ·  admin' : ''}', style: theme.textTheme.bodySmall),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const _Heading('Account'),
          ListTile(leading: const Icon(Icons.badge_outlined), title: const Text('Change your name'), onTap: () => _rename(context)),
          ListTile(leading: const Icon(Icons.password), title: const Text('Change password'), onTap: () => _password(context)),
          ListTile(
            key: const ValueKey('sessions'),
            leading: const Icon(Icons.devices_outlined),
            title: const Text('Signed-in phones'),
            subtitle: const Text('See where you are signed in, and sign out the ones you don\'t use'),
            onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const SessionsScreen())),
          ),
          ListTile(leading: const Icon(Icons.logout), title: const Text('Sign out'), onTap: () => _signOut(context)),
          const _Heading('Recipes'),
          ListTile(
            key: const ValueKey('units'),
            leading: const Icon(Icons.straighten_rounded),
            title: const Text('Units'),
            subtitle: Text(state.units == Units.asWritten ? 'As written' : '${state.units.label}: ${state.units.detail}'),
            onTap: () => _chooseUnits(context),
          ),
          ListTile(
            key: const ValueKey('pantry'),
            leading: const Icon(Icons.home_outlined),
            title: const Text('Always at home'),
            subtitle: const Text('What stays off your grocery lists, like salt and oil'),
            onTap: () => showPantry(context),
          ),
          ListenableBuilder(
            listenable: EveningReminder.instance,
            builder: (context, _) => ListTile(
              key: const ValueKey('evening'),
              leading: const Icon(Icons.nightlight_outlined),
              title: const Text('Reminder the evening before'),
              subtitle: Text(EveningReminder.instance.at == null
                  ? "When tomorrow's meal has to be soaked, marinated or thawed"
                  : 'On, at ${EveningReminder.timeOf(EveningReminder.instance.at!)}'),
              onTap: () => showEvening(context),
            ),
          ),
          ListTile(
            key: const ValueKey('export'),
            leading: const Icon(Icons.download_outlined),
            title: const Text('Export my recipes'),
            subtitle: const Text('All your recipes, photos, folders and lists in one file'),
            onTap: () => _export(context),
          ),
          ListTile(
            key: const ValueKey('import'),
            leading: const Icon(Icons.upload_outlined),
            title: const Text('Import recipes'),
            subtitle: const Text('From Dishstash, Paprika, Mealie or Tandoor; nothing doubles up'),
            onTap: () => _import(context),
          ),
          ListTile(
            key: const ValueKey('my-storage'),
            leading: const Icon(Icons.cloud_queue_rounded),
            title: const Text('My storage'),
            subtitle: const Text('Keep your videos and photos in your own Google Drive, Dropbox or OneDrive'),
            onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const MyStorageScreen())),
          ),
          const PhoneTiles(),
          const _Heading('Server'),
          ListTile(
            leading: const Icon(Icons.dns_outlined),
            title: const Text('Connected to'),
            subtitle: Text(state.server ?? ''),
          ),
          ListTile(leading: const Icon(Icons.swap_horiz), title: const Text('Use a different server'), onTap: () => _changeServer(context)),
          const _Heading('Smart import'),
          ListTile(
            key: const ValueKey('smart-import'),
            leading: const Icon(Icons.auto_awesome_outlined),
            title: const Text('Smart import'),
            subtitle: Text(user?.isAdmin == true
                ? (state.aiEnabled ? 'On. Choose which AIs read your recipes, and who may use them.' : 'Off. Turn on an AI to read messy captions and spoken videos.')
                : (state.aiEnabled ? "On. Use the server's AI or your own keys." : "Off. Use the server's AI or add your own keys.")),
            onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const SmartImportScreen())),
          ),
          ListTile(
            key: const ValueKey('ai-usage'),
            leading: const Icon(Icons.bar_chart_rounded),
            title: const Text('AI usage'),
            subtitle: Text(user?.isAdmin == true ? 'How much AI everyone used, and on what' : 'How much AI you used, on what, and what is left today'),
            onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const UsageScreen())),
          ),
          if (user?.isAdmin == true) ...[
            const _Heading('Admin'),
            ListTile(
              key: const ValueKey('backups'),
              leading: const Icon(Icons.backup_outlined),
              title: const Text('Backups'),
              subtitle: const Text('The server backs itself up every night. Restore or download a copy.'),
              onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const BackupsScreen())),
            ),
            ListTile(
              key: const ValueKey('storage'),
              leading: const Icon(Icons.cloud_outlined),
              title: const Text('Storage'),
              subtitle: state.storageNote.isNotEmpty
                  ? Text(state.storageNote, style: TextStyle(color: theme.colorScheme.error))
                  : const Text('Where videos and photos are kept: this server or cloud storage'),
              onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const StorageScreen())),
            ),
            ListTile(
              leading: const Icon(Icons.group_outlined),
              title: const Text('People on this server'),
              subtitle: const Text('Add accounts, reset passwords'),
              onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const PeopleScreen())),
            ),
          ],
          const _Heading('Help'),
          ListTile(
            key: const ValueKey('guide'),
            leading: const Icon(Icons.menu_book_outlined),
            title: const Text('Guide'),
            subtitle: const Text('How everything works, step by step'),
            onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const GuideScreen())),
          ),
          ListTile(
            leading: const Icon(Icons.receipt_long_outlined),
            title: const Text('Logs'),
            subtitle: Text(user?.isAdmin == true
                ? 'What the server and this phone did, and what went wrong'
                : 'What this phone did, and what went wrong'),
            onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const LogsScreen())),
          ),
          const UpdatesTile(),
          ListTile(
            key: const ValueKey('about'),
            leading: const Icon(Icons.info_outline),
            title: const Text('About Dishstash'),
            subtitle: const Text("Version $appVersion. What's new, who made it, help and licences"),
            onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const AboutScreen())),
          ),
        ],
      ),
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 20, 20, 4),
      child: Text(text, style: Theme.of(context).textTheme.titleMedium?.copyWith(color: Palette.saffron)),
    );
  }
}

