import 'package:material_ui/material_ui.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../util/limits.dart';
import '../widgets/common.dart';
import 'guide_screen.dart';

/// Admin: the server's database backups. One every night (the last 7 kept), one before every restore, and any
/// made with Back up now; copied to cloud storage too when it is connected, so a dead disk loses nothing.
class BackupsScreen extends StatefulWidget {
  const BackupsScreen({super.key});

  @override
  State<BackupsScreen> createState() => _BackupsScreenState();
}

const _kinds = {
  'auto': 'Nightly',
  'manual': 'Made with Back up now',
  'before-restore': 'Taken before a restore',
  'uploaded': 'From a file',
};

class _BackupsScreenState extends State<BackupsScreen> {
  Map<String, dynamic>? _state;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/backups') as Map;
      if (mounted) setState(() => _state = Map<String, dynamic>.from(data));
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _backUpNow() async {
    setState(() => _busy = true);
    try {
      final data = await AppScope.read(context).api.post('/api/backups') as Map;
      if (!mounted) return;
      setState(() => _state = Map<String, dynamic>.from(data));
      showMessage(context, 'Backed up.');
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _restore(Map backup) async {
    final sure = await confirm(
      context,
      title: 'Restore ${backup['when']}?',
      message: 'Everything on the server goes back to how it was then: every account, recipe, folder, list and setting. '
          'What changed since is lost (the server is backed up first, so you can undo this). Photos and videos are not '
          'part of backups. You may need to sign in again.',
      action: 'Restore',
      danger: true,
    );
    if (!sure || !mounted) return;
    final state = AppScope.read(context);
    setState(() => _busy = true);
    try {
      final told = await state.api.post('/api/backups/${backup['name']}/restore');
      final again = told is Map ? (told['reconnect'] as List? ?? const []).join(', ') : '';
      if (mounted) {
        showMessage(context, 'Restored. Everyone signs in again.${again.isEmpty ? '' : ' Their own AI, storage or Instagram sign-in has to be connected again: $again.'}');
      }
      await state.refreshStatus();
      if (!mounted) return;
      if (!state.signedIn) {
        Navigator.of(context).popUntil((route) => route.isFirst); // to the sign-in screen
        return;
      }
      state.recipesChanged();
      await _load();
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _download(Map backup) async {
    final api = AppScope.read(context).api;
    try {
      final data = await api.post('/api/backups/${backup['name']}/download') as Map;
      await Native.openUrl(api.imageUrl(data['url'] as String));
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _fromFile() async {
    final api = AppScope.read(context).api;
    try {
      final data = await api.post('/api/backups/upload') as Map;
      await Native.openUrl(api.imageUrl(data['url'] as String));
      if (mounted) showMessage(context, 'Pick the backup file in the browser. Everything on the server is replaced by it.');
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _choose(Map backup) async {
    final picked = await openSheet<String>(
      context,
      (sheetContext) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            SheetOption(
              key: const ValueKey('backup-restore'),
              icon: Icons.restore,
              label: 'Restore this backup',
              detail: 'The server goes back to ${backup['when']}',
              onTap: () => Navigator.pop(sheetContext, 'restore'),
            ),
            SheetOption(
              key: const ValueKey('backup-download'),
              icon: Icons.download_outlined,
              label: 'Download to this phone',
              detail: 'Keep a copy somewhere else, too',
              onTap: () => Navigator.pop(sheetContext, 'download'),
            ),
            const SizedBox(height: 12),
          ],
        ),
      ),
    );
    if (picked == 'restore') await _restore(backup);
    if (picked == 'download') await _download(backup);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final state = _state;
    final backups = (state?['backups'] as List? ?? const []).whereType<Map>().toList();
    return Scaffold(
      appBar: AppBar(
        title: Text('Backups', style: theme.textTheme.titleLarge),
        actions: const [GuideButton('Backups')],
      ),
      body: state == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
              children: [
                Text(
                  'The server copies its database every night after 3 am and keeps the last 7, plus a copy before every '
                  'restore. With cloud storage connected, each copy goes there too, so a dead disk loses nothing. '
                  'Photos and videos are files, not part of backups: keep them in cloud storage or on a disk you back up.',
                  style: theme.textTheme.bodyMedium,
                ),
                const SizedBox(height: 8),
                Text('Next nightly backup: ${state['next']}', style: theme.textTheme.bodySmall),
                const SizedBox(height: 16),
                FilledButton.icon(
                  key: const ValueKey('back-up-now'),
                  onPressed: _busy ? null : _backUpNow,
                  icon: const Icon(Icons.backup_outlined),
                  label: Text(_busy ? 'Working…' : 'Back up now'),
                ),
                const SizedBox(height: 8),
                OutlinedButton.icon(
                  key: const ValueKey('restore-from-file'),
                  onPressed: _busy ? null : _fromFile,
                  icon: const Icon(Icons.upload_file_outlined),
                  label: const Text('Restore from a file'),
                ),
                const SizedBox(height: 20),
                if (backups.isEmpty)
                  Text('No backups yet.', style: theme.textTheme.bodyMedium)
                else
                  for (final backup in backups)
                    ListTile(
                      key: ValueKey('backup-${backup['name']}'),
                      contentPadding: EdgeInsets.zero,
                      leading: Icon(backup['in_cloud'] == true ? Icons.cloud_done_outlined : Icons.storage_outlined),
                      title: Text('${backup['when']}  ·  ${_kinds[backup['kind']] ?? backup['kind']}'),
                      subtitle: Text([
                        formatBytes((backup['size'] as num?)?.toInt() ?? 0),
                        if (backup['on_server'] == true) 'on the server',
                        if (backup['in_cloud'] == true) 'in cloud storage',
                      ].join('  ·  ')),
                      onTap: _busy ? null : () => _choose(backup),
                    ),
              ],
            ),
    );
  }
}
