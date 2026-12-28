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

/// Admin: where recipe photos and videos are kept. On this server (as always), or in cloud storage —
/// Backblaze B2, Cloudflare R2, another S3 service, Google Drive, Dropbox or OneDrive — up to a limit, so the
/// cloud never charges more than the admin chose. The recipes themselves always stay on the server. Below, the
/// sign-in apps this server needs before anyone (the admin included) can connect Google Drive, Dropbox or OneDrive.
class StorageScreen extends StatefulWidget {
  const StorageScreen({super.key});

  @override
  State<StorageScreen> createState() => _StorageScreenState();
}

const _addresses = {
  'b2': 's3.us-west-004.backblazeb2.com',
  'r2': 'https://<account id>.r2.cloudflarestorage.com',
  's3': 'https://s3.example.com',
};

const _howTo = {
  'b2': 'In Backblaze: create a private bucket, then under Application Keys add a key for that bucket with Read and '
      'Write. The address is the Endpoint shown with the bucket.',
  'r2': 'In Cloudflare: create an R2 bucket, then create an R2 API token with Object Read & Write for it. The address '
      'is the S3 address Cloudflare shows, ending in r2.cloudflarestorage.com.',
  's3': 'Any storage that works like Amazon S3: its address, a bucket, and a key that may read and write it.',
};

const _choices = {
  'b2': 'Backblaze',
  'r2': 'Cloudflare R2',
  's3': 'Other S3',
  'gdrive': 'Google Drive',
  'dropbox': 'Dropbox',
  'onedrive': 'OneDrive',
};

class _StorageScreenState extends State<StorageScreen> {
  Map<String, dynamic>? _state;
  bool _editing = false;
  bool _busy = false;
  String _provider = 'b2';
  String? _problem;
  Timer? _poll;
  String? _waitingFor; // a service being signed in to in the browser
  late final AppLifecycleListener _lifecycle;
  final _endpoint = TextEditingController();
  final _bucket = TextEditingController();
  final _keyId = TextEditingController();
  final _secret = TextEditingController();
  final _region = TextEditingController();

  @override
  void initState() {
    super.initState();
    // back from signing in in the browser: see whether it worked
    _lifecycle = AppLifecycleListener(onResume: _load);
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    _poll?.cancel();
    for (final c in [_endpoint, _bucket, _keyId, _secret, _region]) {
      c.dispose();
    }
    super.dispose();
  }

  /// The repeating check skips while another app (the browser) is in front; coming back loads at once.
  void _loadIfShown() {
    if (appInForeground) _load();
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/storage') as Map;
      if (mounted) _show(data);
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  void _show(Map data) {
    final state = Map<String, dynamic>.from(data);
    final arrived = _waitingFor != null && state['connected'] == true && state['provider'] == _waitingFor;
    setState(() {
      _state = state;
      if (arrived) _waitingFor = null;
      _provider = (_waitingFor ?? state['provider'] ?? 'b2').toString();
      _endpoint.text = (state['endpoint'] ?? '').toString();
      _bucket.text = (state['bucket'] ?? '').toString();
      _keyId.text = (state['key_id'] ?? '').toString();
      _region.text = (state['region'] ?? '').toString();
      _secret.clear();
      _editing = state['connected'] != true;
    });
    if (arrived) showMessage(context, '${state['label']} is connected. A test file went up, was read back and deleted.');
    final moving = state['moving'] is Map && (state['moving'] as Map)['state'] == 'working';
    _poll?.cancel();
    if (moving || _waitingFor != null) _poll = Timer(Duration(seconds: moving ? 2 : 3), _loadIfShown);
    // the warning in Settings follows what this page shows
    unawaited(AppScope.read(context).refreshStatus().catchError((Object _) {}));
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

  Future<void> _connect() async {
    if (_endpoint.text.trim().isEmpty || _bucket.text.trim().isEmpty || _keyId.text.trim().isEmpty) {
      setState(() => _problem = 'Fill in the address, the bucket and the key ID.');
      return;
    }
    if (_secret.text.trim().isEmpty && (_state?['secret_hint'] ?? '') == '') {
      setState(() => _problem = 'Paste the secret key.');
      return;
    }
    setState(() => _problem = null);
    final api = AppScope.read(context).api;
    setState(() => _busy = true);
    try {
      final data = await api.post('/api/storage/test', {
        'provider': _provider,
        'endpoint': _endpoint.text.trim(),
        'bucket': _bucket.text.trim(),
        'key_id': _keyId.text.trim(),
        'secret': _secret.text.trim(),
        'region': _region.text.trim(),
      }) as Map;
      if (!mounted) return;
      _show(data);
      showMessage(context, 'Connected. A test file went up, was read back and deleted.');
    } catch (e) {
      if (mounted) setState(() => _problem = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Google Drive, Dropbox or OneDrive for the whole server: their sign-in page opens in the browser.
  Future<void> _signIn(String service) async {
    final api = AppScope.read(context).api;
    setState(() {
      _busy = true;
      _problem = null;
    });
    try {
      final answer = await api.post('/api/storage/connect', {'provider': service, 'to': 'server'}) as Map;
      final opened = await Native.openUrl(answer['url'].toString());
      if (!mounted) return;
      if (!opened) {
        setState(() => _problem = "Couldn't open the browser.");
        return;
      }
      setState(() => _waitingFor = service);
      _poll?.cancel();
      _poll = Timer(const Duration(seconds: 3), _loadIfShown);
    } catch (e) {
      if (mounted) setState(() => _problem = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _setUpApp(String service) async {
    final apps = _state?['apps'] is Map ? Map<String, dynamic>.from(_state!['apps'] as Map) : const <String, dynamic>{};
    final saved = await showCloudAppSheet(context, service, apps[service] is Map ? apps[service] as Map : const {});
    if (saved != null && mounted) {
      _show(saved);
      showMessage(context, '${cloudServices[service]} is set up. It can be connected now.');
    }
  }

  Future<void> _setOn(bool on) => _call(() => AppScope.read(context).api.put('/api/storage', {'on': on}));

  Future<void> _setLimit() async {
    final current = (_state?['limit_gb'] as num?)?.toDouble() ?? 10;
    final typed = await askText(
      context,
      title: 'Cloud storage limit',
      action: 'Save',
      initial: _plain(current),
      hint: 'GB, for example 10',
      keyboard: const TextInputType.numberWithOptions(decimal: true),
    );
    if (typed == null || !mounted) return;
    final gb = double.tryParse(typed.trim().replaceAll(',', '.'));
    if (gb == null || gb <= 0) {
      showMessage(context, 'Type the limit in GB, for example 10.');
      return;
    }
    await _call(() => AppScope.read(context).api.put('/api/storage', {'limit_gb': gb}));
  }

  Future<void> _move(String to) async {
    final sure = await confirm(
      context,
      title: to == 'cloud' ? 'Move to the cloud?' : 'Bring everything back?',
      message: to == 'cloud'
          ? 'Every video and photo on this server goes up to the cloud, up to your limit, and is then removed from the server.'
          : 'Every video and photo in the cloud comes back to this server and is then deleted from the cloud.',
      action: to == 'cloud' ? 'Move' : 'Bring back',
    );
    if (!sure || !mounted) return;
    await _call(() => AppScope.read(context).api.post('/api/storage/move', {'to': to}));
  }

  Future<void> _disconnect() async {
    final sure = await confirm(
      context,
      title: 'Disconnect cloud storage?',
      message: 'New videos and photos stay on this server. The keys or the sign-in are forgotten.',
      action: 'Disconnect',
      danger: true,
    );
    if (!sure || !mounted) return;
    await _call(() => AppScope.read(context).api.delete('/api/storage'));
  }

  static String _plain(double gb) => gb == gb.roundToDouble() ? gb.toStringAsFixed(0) : gb.toString();

  Widget _usage(ThemeData theme, Map<String, dynamic> state) {
    final cloudBytes = (state['cloud_bytes'] as num?)?.toInt() ?? 0;
    final limitGb = (state['limit_gb'] as num?)?.toDouble() ?? 10;
    final limitBytes = limitGb * 1024 * 1024 * 1024;
    final double part = limitBytes > 0 ? (cloudBytes / limitBytes).clamp(0.0, 1.0).toDouble() : 0.0;
    final note = (state['note'] ?? '').toString();
    final connected = state['connected'] == true;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('On this server: ${formatBytes((state['server_bytes'] as num?)?.toInt() ?? 0)}', style: theme.textTheme.titleMedium),
            if (connected) ...[
              const SizedBox(height: 12),
              Text(
                'In the cloud: ${formatBytes(cloudBytes)} of ${_plain(limitGb)} GB  ·  ${state['cloud_files'] ?? 0} files',
                key: const ValueKey('cloud-usage'),
                style: theme.textTheme.titleMedium,
              ),
              const SizedBox(height: 8),
              ClipRRect(
                borderRadius: BorderRadius.circular(4),
                child: LinearProgressIndicator(
                  value: part,
                  minHeight: 8,
                  backgroundColor: theme.colorScheme.surfaceContainerLow,
                  color: part >= 0.8 ? theme.colorScheme.error : Palette.saffron,
                ),
              ),
            ],
            if (note.isNotEmpty) ...[
              const SizedBox(height: 10),
              Text(note, style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.error)),
            ],
          ],
        ),
      ),
    );
  }

  List<Widget> _connectionForm(ThemeData theme, Map<String, dynamic> state) {
    return [
      Text('Connect cloud storage', style: theme.textTheme.titleLarge),
      const SizedBox(height: 10),
      Wrap(
        key: const ValueKey('cloud-provider'),
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final entry in _choices.entries)
            ChoiceChip(
              key: ValueKey('cloud-choice-${entry.key}'),
              label: Text(entry.value),
              selected: _provider == entry.key,
              onSelected: (_) => setState(() {
                _provider = entry.key;
                _problem = null;
              }),
            ),
        ],
      ),
      const SizedBox(height: 12),
      if (cloudServices.containsKey(_provider)) ..._signInForm(theme, state) else ..._keyForm(theme, state),
      if (state['connected'] == true)
        TextButton(onPressed: () => setState(() => _editing = false), child: const Text('Cancel')),
    ];
  }

  List<Widget> _signInForm(ThemeData theme, Map<String, dynamic> state) {
    final name = cloudServices[_provider]!;
    final apps = state['apps'] is Map ? Map<String, dynamic>.from(state['apps'] as Map) : const <String, dynamic>{};
    final ready = apps[_provider] is Map && (apps[_provider] as Map)['ready'] == true;
    return [
      Text(
        ready
            ? 'Sign in with the account whose $name should keep everyone\'s videos and photos. Dishstash only uses its '
                'own folder in it. Anyone can also connect their own in Settings → My storage.'
            : '$name needs this server\'s own sign-in app first: set it up under Sign-in apps, below.',
        key: const ValueKey('cloud-sign-in-text'),
        style: theme.textTheme.bodyMedium,
      ),
      if (_problem != null) ...[
        const SizedBox(height: 10),
        Text(_problem!, key: const ValueKey('cloud-problem'), style: TextStyle(color: theme.colorScheme.error)),
      ],
      const SizedBox(height: 16),
      if (_waitingFor == _provider)
        Row(
          children: [
            const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)),
            const SizedBox(width: 12),
            Expanded(child: Text('Finish signing in to $name in the browser, then come back.', style: theme.textTheme.bodyMedium)),
          ],
        )
      else
        FilledButton.icon(
          key: const ValueKey('cloud-sign-in'),
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
          onPressed: _busy || !ready ? null : () => _signIn(_provider),
          icon: const Icon(Icons.login_rounded),
          label: Text('Connect $name'),
        ),
    ];
  }

  List<Widget> _keyForm(ThemeData theme, Map<String, dynamic> state) {
    final hint = (state['secret_hint'] ?? '').toString();
    return [
      Text(_howTo[_provider] ?? '', style: theme.textTheme.bodySmall),
      const SizedBox(height: 14),
      TextField(
        key: const ValueKey('cloud-endpoint'),
        controller: _endpoint,
        autocorrect: false,
        keyboardType: TextInputType.url,
        decoration: fieldDecoration(context, label: 'Address', hint: _addresses[_provider]),
      ),
      const SizedBox(height: 12),
      TextField(
        key: const ValueKey('cloud-bucket'),
        controller: _bucket,
        autocorrect: false,
        decoration: fieldDecoration(context, label: 'Bucket'),
      ),
      const SizedBox(height: 12),
      TextField(
        key: const ValueKey('cloud-key-id'),
        controller: _keyId,
        autocorrect: false,
        decoration: fieldDecoration(context, label: 'Key ID'),
      ),
      const SizedBox(height: 12),
      TextField(
        key: const ValueKey('cloud-secret'),
        controller: _secret,
        autocorrect: false,
        obscureText: true,
        decoration: fieldDecoration(context, label: 'Secret key', hint: hint.isEmpty ? null : 'Saved $hint. Leave empty to keep it.'),
      ),
      if (_provider == 's3') ...[
        const SizedBox(height: 12),
        TextField(
          controller: _region,
          autocorrect: false,
          decoration: fieldDecoration(context, label: 'Region', hint: 'us-east-1'),
        ),
      ],
      if (_problem != null) ...[
        const SizedBox(height: 10),
        Text(_problem!, key: const ValueKey('cloud-problem'), style: TextStyle(color: theme.colorScheme.error)),
      ],
      const SizedBox(height: 16),
      FilledButton(
        key: const ValueKey('cloud-connect'),
        style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
        onPressed: _busy ? null : _connect,
        child: Text(_busy ? 'Testing…' : 'Test and connect'),
      ),
    ];
  }

  /// Google Drive, Dropbox and OneDrive: this server's own sign-in app for each, set up once by the admin.
  List<Widget> _signInApps(ThemeData theme, Map<String, dynamic> state) {
    final apps = state['apps'] is Map ? Map<String, dynamic>.from(state['apps'] as Map) : const <String, dynamic>{};
    return [
      const SizedBox(height: 28),
      Text('Sign-in apps', style: theme.textTheme.titleLarge),
      const SizedBox(height: 6),
      Text(
        'Before anyone can connect Google Drive, Dropbox or OneDrive, for the server or for themselves, this server '
        'needs its own sign-in app for it: a one-time setup in each service\'s developer site.',
        style: theme.textTheme.bodySmall,
      ),
      for (final entry in cloudServices.entries)
        ListTile(
          key: ValueKey('cloud-app-${entry.key}'),
          contentPadding: EdgeInsets.zero,
          leading: Icon(
            apps[entry.key] is Map && (apps[entry.key] as Map)['ready'] == true ? Icons.check_circle_rounded : Icons.radio_button_unchecked,
            color: apps[entry.key] is Map && (apps[entry.key] as Map)['ready'] == true ? Palette.saffron : null,
          ),
          title: Text(entry.value),
          subtitle: Text(apps[entry.key] is Map && (apps[entry.key] as Map)['ready'] == true ? 'Set up' : 'Not set up'),
          trailing: const Icon(Icons.chevron_right_rounded),
          onTap: _busy ? null : () => _setUpApp(entry.key),
        ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final state = _state;
    final moving = state?['moving'] is Map ? Map<String, dynamic>.from(state!['moving'] as Map) : const <String, dynamic>{};
    final working = moving['state'] == 'working';
    return Scaffold(
      appBar: AppBar(
        title: Text('Storage', style: theme.textTheme.titleLarge),
        actions: const [GuideButton('Storage')],
      ),
      body: state == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
              children: [
                Text(
                  'Recipe videos and photos are kept on this server. You can keep them in cloud storage instead; '
                  'the recipes themselves always stay here. Nothing goes up past your limit, so the cloud never '
                  'charges more than you chose: when it is full, new ones stay on the server.',
                  style: theme.textTheme.bodyMedium,
                ),
                const SizedBox(height: 16),
                _usage(theme, state),
                const SizedBox(height: 20),
                if (_editing)
                  ..._connectionForm(theme, state)
                else ...[
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.cloud_done_outlined),
                    title: Text(cloudServices.containsKey(state['provider'])
                        ? '${state['label']}'
                        : '${(state['providers'] as Map?)?[state['provider']] ?? 'Cloud storage'}  ·  ${state['bucket']}'),
                    subtitle: Text(cloudServices.containsKey(state['provider'])
                        ? 'Only Dishstash\'s own folder in it is used.'
                        : '${state['endpoint']}  ·  key ${state['key_id']}'),
                    trailing: TextButton(onPressed: () => setState(() => _editing = true), child: const Text('Change')),
                  ),
                  SwitchListTile(
                    key: const ValueKey('cloud-on'),
                    contentPadding: EdgeInsets.zero,
                    value: state['on'] == true,
                    activeThumbColor: Palette.saffron,
                    onChanged: _busy ? null : _setOn,
                    title: const Text('Keep new videos and photos in the cloud'),
                    subtitle: const Text('They are saved here first, then moved up in the background.'),
                  ),
                  ListTile(
                    key: const ValueKey('cloud-limit'),
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.speed_outlined),
                    title: Text('Limit: ${_plain((state['limit_gb'] as num?)?.toDouble() ?? 10)} GB'),
                    subtitle: Text(cloudServices.containsKey(state['provider'])
                        ? 'Nothing goes up past this, and the account\'s own space counts too. You get a warning at 80%.'
                        : 'Backblaze and Cloudflare each give 10 GB free. You get a warning at 80%.'),
                    onTap: _busy ? null : _setLimit,
                  ),
                  const SizedBox(height: 8),
                  if (working)
                    Text('Moving files: ${moving['done']} of ${moving['total']}…', style: theme.textTheme.bodyMedium)
                  else if ((moving['message'] ?? '').toString().isNotEmpty)
                    Text(moving['message'].toString(), style: theme.textTheme.bodySmall),
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    key: const ValueKey('move-to-cloud'),
                    onPressed: _busy || working ? null : () => _move('cloud'),
                    icon: const Icon(Icons.cloud_upload_outlined),
                    label: const Text('Move what is on the server to the cloud'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    key: const ValueKey('move-to-server'),
                    onPressed: _busy || working || (state['cloud_files'] ?? 0) == 0 ? null : () => _move('server'),
                    icon: const Icon(Icons.cloud_download_outlined),
                    label: const Text('Bring everything back to the server'),
                  ),
                  const SizedBox(height: 8),
                  TextButton(
                    onPressed: _busy || working || (state['cloud_files'] ?? 0) != 0 ? null : _disconnect,
                    child: const Text('Disconnect'),
                  ),
                ],
                ..._signInApps(theme, state),
              ],
            ),
    );
  }
}
