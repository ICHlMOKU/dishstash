import 'package:material_ui/material_ui.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// Admin: point smart import at Ollama, choose its model, and sign the server in to Instagram, TikTok and Facebook.
class SmartImportScreen extends StatefulWidget {
  const SmartImportScreen({super.key});

  @override
  State<SmartImportScreen> createState() => _SmartImportScreenState();
}

class _SmartImportScreenState extends State<SmartImportScreen> {
  final _url = TextEditingController();
  List<String> _models = [];
  String _model = '';
  bool _transcribe = true;
  String _whisper = 'small';
  final Map<String, bool> _signedIn = {'instagram': false, 'tiktok': false, 'facebook': false};
  String? _signingIn;
  bool _loaded = false;
  bool _checking = false;
  bool _saving = false;
  String? _checkMessage;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _url.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/settings') as Map;
      if (!mounted) return;
      setState(() {
        _url.text = (data['ollama_url'] ?? '').toString();
        _model = (data['ollama_model'] ?? '').toString();
        _transcribe = data['transcribe'] == true;
        _whisper = (data['whisper_model'] ?? 'small').toString();
        _readSignIns(data);
        _loaded = true;
      });
      if (_url.text.isNotEmpty) await _check();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _check() async {
    final api = AppScope.read(context).api;
    setState(() {
      _checking = true;
      _checkMessage = null;
    });
    try {
      final data = await api.post('/api/settings/test-ai', {'ollama_url': _url.text.trim()}) as Map;
      final models = (data['models'] as List).map((m) => m.toString()).toList();
      if (!mounted) return;
      setState(() {
        _models = models;
        if (_model.isEmpty && models.isNotEmpty) _model = models.first;
        _checkMessage = models.isEmpty
            ? 'Ollama answered, but it has no models yet. Add one in Ollama first, for example gemma3:4b.'
            : 'Connected. Pick the model to use.';
      });
    } catch (e) {
      if (mounted) setState(() => _checkMessage = e.toString());
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  Future<void> _save() async {
    final state = AppScope.read(context);
    setState(() => _saving = true);
    try {
      await state.api.put('/api/settings', {
        'ollama_url': _url.text.trim(),
        'ollama_model': _url.text.trim().isEmpty ? '' : _model,
        'transcribe': _transcribe,
        'whisper_model': _whisper,
      });
      await state.refreshStatus();
      if (mounted) showMessage(context, state.aiEnabled ? 'Smart import is on.' : 'Smart import is off.');
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  void _readSignIns(Map data) {
    _signedIn['instagram'] = data['instagram_login'] == true;
    _signedIn['tiktok'] = data['tiktok_login'] == true;
    _signedIn['facebook'] = data['facebook_login'] == true;
  }

  Future<void> _signIn(String platform, String name) async {
    final api = AppScope.read(context).api;
    setState(() => _signingIn = platform);
    try {
      final cookies = await Native.signIn(platform);
      if (cookies == null || !mounted) return;
      final data = await api.post('/api/settings/login/$platform', {'cookies': cookies}) as Map;
      if (!mounted) return;
      setState(() => _readSignIns(data));
      showMessage(context, 'Signed in to $name. Videos from $name will now download.');
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => _signingIn = null);
    }
  }

  Future<void> _signOut(String platform) async {
    final api = AppScope.read(context).api;
    try {
      final data = await api.delete('/api/settings/login/$platform') as Map;
      await Native.forgetSignIns();
      if (mounted) setState(() => _readSignIns(data));
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Widget _signInRow(ThemeData theme, String platform, String name) {
    final signedIn = _signedIn[platform] == true;
    final busy = _signingIn == platform;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(name, style: theme.textTheme.titleMedium),
                Text(signedIn ? 'Signed in' : 'Not signed in', style: theme.textTheme.bodySmall),
              ],
            ),
          ),
          if (signedIn)
            OutlinedButton(onPressed: () => _signOut(platform), child: const Text('Sign out'))
          else
            FilledButton.tonal(
              onPressed: _signingIn != null ? null : () => _signIn(platform, name),
              child: Text(busy ? 'Signing in…' : 'Sign in'),
            ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text('Smart import', style: theme.textTheme.titleLarge)),
      body: !_loaded
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
              children: [
                Text(
                  'Smart import uses Ollama on your server to turn messy captions, pasted text, scanned pages and '
                  'spoken videos into clean recipes, and to suggest cheaper ingredients. Without it, Dishstash still '
                  'reads recipe websites and well-laid-out captions.',
                  style: theme.textTheme.bodyMedium,
                ),
                const SizedBox(height: 20),
                TextField(
                  controller: _url,
                  keyboardType: TextInputType.url,
                  autocorrect: false,
                  decoration: fieldDecoration(context, label: 'Ollama address', hint: 'http://192.168.1.20:11434'),
                ),
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  onPressed: _checking ? null : _check,
                  icon: const Icon(Icons.wifi_tethering),
                  label: Text(_checking ? 'Checking…' : 'Check connection'),
                ),
                if (_checkMessage != null) ...[
                  const SizedBox(height: 8),
                  Text(_checkMessage!, style: theme.textTheme.bodySmall),
                ],
                if (_models.isNotEmpty) ...[
                  const SizedBox(height: 16),
                  Text('Model', style: theme.textTheme.titleMedium),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final model in _models)
                        ChoiceChip(
                          label: Text(model),
                          selected: model == _model,
                          showCheckmark: false,
                          selectedColor: Palette.saffron,
                          labelStyle: TextStyle(color: model == _model ? Palette.onSaffron : theme.colorScheme.onSurface),
                          onSelected: (_) => setState(() => _model = model),
                        ),
                    ],
                  ),
                ],
                const SizedBox(height: 20),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  value: _transcribe,
                  activeThumbColor: Palette.saffron,
                  onChanged: (value) => setState(() => _transcribe = value),
                  title: const Text('Listen to videos'),
                  subtitle: const Text("Write down what's said in each saved video and read the recipe from it together with the caption."),
                ),
                if (_transcribe) ...[
                  const SizedBox(height: 4),
                  Text('Listening accuracy', style: theme.textTheme.titleMedium),
                  const SizedBox(height: 8),
                  SegmentedButton<String>(
                    showSelectedIcon: false,
                    segments: const [
                      ButtonSegment(value: 'tiny', label: Text('Fastest')),
                      ButtonSegment(value: 'base', label: Text('Balanced')),
                      ButtonSegment(value: 'small', label: Text('Most accurate')),
                    ],
                    selected: {_whisper == 'medium' ? 'small' : _whisper},
                    onSelectionChanged: (value) => setState(() => _whisper = value.first),
                  ),
                ],
                const SizedBox(height: 20),
                FilledButton(
                  style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
                  onPressed: _saving ? null : _save,
                  child: Text(_saving ? 'Saving…' : 'Save'),
                ),
                const SizedBox(height: 36),
                Text('Instagram, TikTok and Facebook', style: theme.textTheme.titleLarge),
                const SizedBox(height: 6),
                Text(
                  'Sign in so your server can download the videos you save and listen to them. You sign in on '
                  "the site's own page; your password goes only to them.",
                  style: theme.textTheme.bodyMedium,
                ),
                const SizedBox(height: 14),
                _signInRow(theme, 'instagram', 'Instagram'),
                _signInRow(theme, 'tiktok', 'TikTok'),
                _signInRow(theme, 'facebook', 'Facebook'),
              ],
            ),
    );
  }
}
