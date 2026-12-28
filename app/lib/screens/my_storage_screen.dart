import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/foreground.dart';
import '../util/limits.dart';
import '../widgets/common.dart';
import 'cloud_app_sheet.dart';
import 'guide_screen.dart';

/// Everyone: keep your own recipes' videos and photos in your own Google Drive, Dropbox or OneDrive, instead of
/// on the server. Only Dishstash's own folder in it is used, and the recipes themselves stay on the server.
class MyStorageScreen extends StatefulWidget {
  const MyStorageScreen({super.key});

  @override
  State<MyStorageScreen> createState() => _MyStorageScreenState();
}

class _MyStorageScreenState extends State<MyStorageScreen> {
  Map<String, dynamic>? _state;
  bool _busy = false;
  String? _waitingFor; // a service being signed in to in the browser
  Timer? _poll;
  late final AppLifecycleListener _lifecycle;

  @override
  void initState() {
    super.initState();
    // back from signing in in the browser: see whether it worked
    _lifecycle = AppLifecycleListener(onResume: _load);
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _poll?.cancel();
    _lifecycle.dispose();
    super.dispose();
  }

  /// The repeating check skips while another app (the browser) is in front; coming back loads at once.
  void _loadIfShown() {
    if (appInForeground) _load();
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/me/storage') as Map;
      if (mounted) _show(data);
    } catch (e) {
      if (mounted && _waitingFor == null) showError(context, e);
    }
  }

  void _show(Map data) {
    final state = Map<String, dynamic>.from(data);
    final connected = state['connected'] == true;
    final arrived = _waitingFor != null && connected && state['provider'] == _waitingFor;
    setState(() {
      _state = state;
      if (arrived) _waitingFor = null;
    });
    if (arrived) showMessage(context, '${state['name']} is connected. Your new videos and photos go there.');
    final moving = state['moving'] is Map && (state['moving'] as Map)['state'] == 'working';
    _poll?.cancel();
    if (moving || _waitingFor != null) _poll = Timer(const Duration(seconds: 3), _loadIfShown);
  }

  Future<void> _call(Future<dynamic> Function() request) async {
    setState(() => _busy = true);
    try {
      final data = await request() as Map;
      if (mounted) _show(data);
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _connect(String service) async {
    final api = AppScope.read(context).api;
    setState(() => _busy = true);
    try {
      final answer = await api.post('/api/storage/connect', {'provider': service, 'to': 'me'}) as Map;
      final opened = await Native.openUrl(answer['url'].toString());
      if (!mounted) return;
      if (!opened) {
        showMessage(context, "Couldn't open the browser.");
        return;
      }
      setState(() => _waitingFor = service);
      _poll?.cancel();
      _poll = Timer(const Duration(seconds: 3), _loadIfShown);
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _move(String to) async {
    final name = (_state?['name'] ?? 'your storage').toString();
    final sure = await confirm(
      context,
      title: to == 'cloud' ? 'Move them to $name?' : 'Bring them back?',
      message: to == 'cloud'
          ? 'Every video and photo of your recipes that is on the server goes up to your $name, and is then '
              'removed from the server.'
          : 'Every video and photo in your $name comes back to the server and is then deleted from $name.',
      action: to == 'cloud' ? 'Move' : 'Bring back',
    );
    if (!sure || !mounted) return;
    await _call(() => AppScope.read(context).api.post('/api/me/storage/move', {'to': to}));
  }

  /// A limit of their own for their own storage: Google Drive's free space is shared with Gmail and Photos.
  Future<void> _setLimit() async {
    final current = (_state?['limit_gb'] as num?)?.toDouble();
    final typed = await askText(
      context,
      title: 'Your limit',
      action: 'Save',
      initial: current == null ? '' : _plain(current),
      hint: 'GB, for example 5. Type 0 for no limit',
      keyboard: const TextInputType.numberWithOptions(decimal: true),
    );
    if (typed == null || !mounted) return;
    final text = typed.trim().replaceAll(',', '.');
    final gb = text.isEmpty ? 0.0 : double.tryParse(text);
    if (gb == null || gb < 0) {
      showMessage(context, 'Type the limit in GB, for example 5, or 0 for no limit.');
      return;
    }
    await _call(() => AppScope.read(context).api.put('/api/me/storage', {'limit_gb': gb}));
  }

  Future<void> _disconnect() async {
    final name = (_state?['name'] ?? 'it').toString();
    final sure = await confirm(
      context,
      title: 'Disconnect $name?',
      message: 'Your new videos and photos stay on the server again. Dishstash forgets the sign-in.',
      action: 'Disconnect',
      danger: true,
    );
    if (!sure || !mounted) return;
    await _call(() => AppScope.read(context).api.delete('/api/me/storage'));
  }

  Widget _connected(ThemeData theme, Map<String, dynamic> state) {
    final usage = state['usage'] is Map ? Map<String, dynamic>.from(state['usage'] as Map) : null;
    final used = (usage?['used'] as num?)?.toInt() ?? 0;
    final total = (usage?['total'] as num?)?.toInt() ?? 0;
    final moving = state['moving'] is Map ? Map<String, dynamic>.from(state['moving'] as Map) : const <String, dynamic>{};
    final working = moving['state'] == 'working';
    final files = (state['files'] as num?)?.toInt() ?? 0;
    final limit = (state['limit_gb'] as num?)?.toDouble();
    final note = (state['note'] ?? '').toString();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Card(
          margin: EdgeInsets.zero,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Icon(Icons.cloud_done_outlined, color: Palette.saffron),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('${state['name']}', key: const ValueKey('my-storage-name'), style: theme.textTheme.titleMedium),
                          if ((state['account'] ?? '').toString().isNotEmpty)
                            Text('${state['account']}', style: theme.textTheme.bodySmall),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Text(
                  'Your videos and photos there: ${formatBytes((state['bytes'] as num?)?.toInt() ?? 0)}  ·  $files files',
                  key: const ValueKey('my-storage-files'),
                  style: theme.textTheme.bodyMedium,
                ),
                if (total > 0) ...[
                  const SizedBox(height: 10),
                  Text('${formatBytes(used)} of ${formatBytes(total)} used in the whole account', style: theme.textTheme.bodySmall),
                  const SizedBox(height: 6),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(4),
                    child: LinearProgressIndicator(
                      value: (used / total).clamp(0.0, 1.0).toDouble(),
                      minHeight: 8,
                      backgroundColor: theme.colorScheme.surfaceContainerLow,
                      color: used >= total * 0.9 ? theme.colorScheme.error : Palette.saffron,
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
        const SizedBox(height: 8),
        SwitchListTile(
          key: const ValueKey('my-storage-on'),
          contentPadding: EdgeInsets.zero,
          value: state['on'] == true,
          activeThumbColor: Palette.saffron,
          onChanged: _busy ? null : (on) => _call(() => AppScope.read(context).api.put('/api/me/storage', {'on': on})),
          title: Text('Keep my new videos and photos in ${state['name']}'),
          subtitle: const Text('They are saved on the server first, then moved up in the background.'),
        ),
        ListTile(
          key: const ValueKey('my-storage-limit'),
          contentPadding: EdgeInsets.zero,
          leading: const Icon(Icons.speed_outlined),
          title: Text(limit == null ? 'Limit: none' : 'Limit: ${_plain(limit)} GB'),
          subtitle: Text(limit == null
              ? 'Only your account\'s own space. Set one to keep room for the rest of your account.'
              : 'Nothing goes up past this; new videos and photos then stay on the server.'),
          trailing: const Icon(Icons.edit_outlined),
          onTap: _busy ? null : _setLimit,
        ),
        if (note.isNotEmpty) ...[
          Text(note, key: const ValueKey('my-storage-note'), style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.error)),
          const SizedBox(height: 8),
        ],
        const SizedBox(height: 8),
        if (working)
          Text('Moving files: ${moving['done']} of ${moving['total']}…', style: theme.textTheme.bodyMedium)
        else if ((moving['message'] ?? '').toString().isNotEmpty)
          Text(moving['message'].toString(), style: theme.textTheme.bodySmall),
        const SizedBox(height: 8),
        OutlinedButton.icon(
          key: const ValueKey('my-move-up'),
          onPressed: _busy || working ? null : () => _move('cloud'),
          icon: const Icon(Icons.cloud_upload_outlined),
          label: Text('Move my videos and photos on the server to ${state['name']}'),
        ),
        const SizedBox(height: 8),
        OutlinedButton.icon(
          key: const ValueKey('my-move-back'),
          onPressed: _busy || working || files == 0 ? null : () => _move('server'),
          icon: const Icon(Icons.cloud_download_outlined),
          label: const Text('Bring them all back to the server'),
        ),
        const SizedBox(height: 8),
        TextButton(
          key: const ValueKey('my-disconnect'),
          onPressed: _busy || working || files != 0 ? null : _disconnect,
          child: const Text('Disconnect'),
        ),
        if (files != 0)
          Text('To disconnect, bring them back to the server first.', style: theme.textTheme.bodySmall),
      ],
    );
  }

  List<Widget> _choices(ThemeData theme, Map<String, dynamic> state) {
    final available = (state['available'] as List? ?? const []).map((e) => Map<String, dynamic>.from(e as Map)).toList();
    final isAdmin = AppScope.of(context).user?.isAdmin == true;
    final serverCloud = (state['server_cloud'] ?? '').toString();
    return [
      Text(
        serverCloud.isEmpty ? 'Now: on the server.' : 'Now: in the server\'s cloud storage ($serverCloud).',
        key: const ValueKey('my-storage-now'),
        style: theme.textTheme.titleMedium,
      ),
      const SizedBox(height: 16),
      if (available.isEmpty)
        Text(
          isAdmin
              ? 'Set up Google Drive, Dropbox or OneDrive first, in Settings → Storage → Sign-in apps.'
              : "The admin hasn't set up Google Drive, Dropbox or OneDrive on this server yet.",
          key: const ValueKey('my-storage-none'),
          style: theme.textTheme.bodyMedium,
        )
      else ...[
        for (final service in available) ...[
          FilledButton.icon(
            key: ValueKey('connect-${service['id']}'),
            style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50), backgroundColor: Palette.saffron),
            onPressed: _busy ? null : () => _connect(service['id'].toString()),
            icon: const Icon(Icons.login_rounded),
            label: Text('Connect ${service['name']}'),
          ),
          const SizedBox(height: 10),
        ],
        Text(
          'You sign in on its own page in the browser, then come back here. Dishstash only uses its own folder in '
          'your account.',
          style: theme.textTheme.bodySmall,
        ),
      ],
      if (_waitingFor != null) ...[
        const SizedBox(height: 16),
        Row(
          children: [
            const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                'Finish signing in to ${cloudServices[_waitingFor] ?? _waitingFor} in the browser, then come back.',
                key: const ValueKey('my-storage-waiting'),
                style: theme.textTheme.bodyMedium,
              ),
            ),
          ],
        ),
      ],
    ];
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final state = _state;
    return Scaffold(
      appBar: AppBar(
        title: Text('My storage', style: theme.textTheme.titleLarge),
        actions: const [GuideButton('Storage')],
      ),
      body: state == null
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
                children: [
                  Text(
                    'Keep your recipes\' videos and photos in your own Google Drive, Dropbox or OneDrive. The recipes '
                    'themselves stay on the server, and what is in your account doesn\'t count toward the storage limit the admin set for you.',
                    style: theme.textTheme.bodyMedium,
                  ),
                  const SizedBox(height: 20),
                  if (state['connected'] == true) _connected(theme, state) else ..._choices(theme, state),
                ],
              ),
            ),
    );
  }
}

/// 5.0 → "5", 2.5 → "2.5".
String _plain(double value) => value == value.roundToDouble() ? value.round().toString() : value.toString();
