import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/ai_provider_card.dart';
import '../widgets/common.dart';

/// The AIs smart import may use (each with its own switch, tried in order).
/// The admin sets up the server's AIs, chooses whether everyone may use them, sets listening to videos and signs
/// the server in to Instagram, TikTok and Facebook. Anyone else picks the server's AI or their own keys.
class SmartImportScreen extends StatefulWidget {
  const SmartImportScreen({super.key});

  @override
  State<SmartImportScreen> createState() => _SmartImportScreenState();
}

class _SmartImportScreenState extends State<SmartImportScreen> {
  List<AiProvider> _providers = [];
  bool _shared = true;
  String _source = 'server';
  bool _serverReady = false;
  bool _transcribe = true;
  String _whisper = 'small';
  final Map<String, bool> _signedIn = {'instagram': false, 'tiktok': false, 'facebook': false};
  String? _signingIn;
  bool _loaded = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/settings') as Map;
      if (!mounted) return;
      setState(() {
        _read(data);
        _loaded = true;
      });
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  void _read(Map data) {
    _providers = AiProvider.listFrom(data);
    _shared = data['ai_shared'] != false;
    _source = data['ai_source'] == 'own' ? 'own' : 'server';
    _serverReady = data['server_ai_ready'] == true;
    _transcribe = data['transcribe'] == true;
    _whisper = (data['whisper_model'] ?? 'small').toString();
    _readSignIns(data);
  }

  /// After any change to an AI: show the server's new settings and let the rest of the app know
  /// whether smart import is on (it decides whether "Make it cheaper" and "Nutrition" show).
  Future<void> _onSettings(Map data) async {
    setState(() => _read(data));
    await AppScope.read(context).refreshStatus();
  }

  /// A card was dragged from [from] to [to] (its place once it's out of the list): show the new order at once
  /// and save it on the server.
  Future<void> _reorder(int from, int to) async {
    if (to == from) return;
    final api = AppScope.read(context).api;
    final before = _providers;
    final order = List.of(_providers);
    order.insert(to, order.removeAt(from));
    setState(() => _providers = order);
    try {
      final data = await api.put('/api/settings/ai-order', {'order': order.map((p) => p.kind).toList()}) as Map;
      if (mounted) await _onSettings(data);
    } catch (e) {
      if (!mounted) return;
      setState(() => _providers = before);
      showError(context, e);
    }
  }

  /// The card being dragged, lifted off the page with a shadow.
  Widget _lifted(Widget child, int index, Animation<double> animation) {
    return AnimatedBuilder(
      animation: animation,
      builder: (context, child) {
        final lift = Curves.easeOut.transform(animation.value);
        return Material(
          type: MaterialType.transparency,
          child: Stack(
            children: [
              Positioned.fill(
                bottom: 12,
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(22),
                    boxShadow: [
                      BoxShadow(color: Colors.black.withValues(alpha: 0.2 * lift), blurRadius: 24 * lift, offset: Offset(0, 8 * lift)),
                    ],
                  ),
                ),
              ),
              child!,
            ],
          ),
        );
      },
      child: child,
    );
  }

  bool get _isAdmin => AppScope.read(context).user?.isAdmin == true;

  /// The admin's switch: may everyone on this server use these AIs?
  Future<void> _setShared(bool shared) async {
    final api = AppScope.read(context).api;
    setState(() => _shared = shared);
    try {
      final data = await api.put('/api/settings/ai-shared', {'shared': shared}) as Map;
      if (mounted) await _onSettings(data);
    } catch (e) {
      if (!mounted) return;
      setState(() => _shared = !shared);
      showError(context, e);
    }
  }

  /// Anyone else: the server's AI or their own keys.
  Future<void> _setSource(String source) async {
    final api = AppScope.read(context).api;
    final before = _source;
    setState(() => _source = source);
    try {
      final data = await api.put('/api/settings/ai-source', {'source': source}) as Map;
      if (mounted) await _onSettings(data);
    } catch (e) {
      if (!mounted) return;
      setState(() => _source = before);
      showError(context, e);
    }
  }

  /// What the server's AI means for this person right now.
  String get _serverLine {
    if (!_shared) return 'The admin has turned off the shared AI. Choose My own keys to use your own.';
    if (!_serverReady) return "The server has no AI set up yet. Choose My own keys to use your own.";
    return "Your recipes are read by the AI the admin set up. There's nothing to set here.";
  }

  Future<void> _saveListening({bool? transcribe, String? whisper}) async {
    setState(() {
      if (transcribe != null) _transcribe = transcribe;
      if (whisper != null) _whisper = whisper;
    });
    try {
      await AppScope.read(context).api.put('/api/settings', {
        'transcribe': transcribe,
        'whisper_model': whisper,
      }..removeWhere((key, value) => value == null));
    } catch (e) {
      if (mounted) showError(context, e);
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
    final admin = _isAdmin;
    final showCards = admin || _source == 'own';
    return Scaffold(
      appBar: AppBar(title: Text('Smart import', style: theme.textTheme.titleLarge)),
      body: !_loaded
          ? const Center(child: CircularProgressIndicator())
          : CustomScrollView(
              slivers: [
                SliverPadding(
                  padding: const EdgeInsets.fromLTRB(20, 8, 20, 16),
                  sliver: SliverToBoxAdapter(
                    child: Text(
                      'Smart import uses AI to turn messy captions, pasted text, scanned pages and spoken videos into clean '
                      'recipes, to work out nutrition and to suggest cheaper ingredients. Turn on one AI or several: the top '
                      'one that is on is asked first, and the next one takes over if it fails. Drag a card by its handle to '
                      'change the order. Without any, Dishstash still reads recipe websites and well-laid-out captions.',
                      style: theme.textTheme.bodyMedium,
                    ),
                  ),
                ),
                SliverPadding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 12),
                  sliver: SliverToBoxAdapter(
                    child: admin
                        ? SwitchListTile(
                            key: const ValueKey('ai-shared'),
                            contentPadding: EdgeInsets.zero,
                            value: _shared,
                            activeThumbColor: Palette.saffron,
                            onChanged: _setShared,
                            title: const Text('Share my AI with everyone'),
                            subtitle: Text(_shared
                                ? 'People on this server use these AIs with your keys, within the limits you set in People.'
                                : 'Off: people use their own keys. Without their own, their recipes are read without AI.'),
                          )
                        : Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              SegmentedButton<String>(
                                key: const ValueKey('ai-source'),
                                showSelectedIcon: false,
                                segments: const [
                                  ButtonSegment(value: 'server', label: Text("Server's AI")),
                                  ButtonSegment(value: 'own', label: Text('My own keys')),
                                ],
                                selected: {_source},
                                onSelectionChanged: (value) => _setSource(value.first),
                              ),
                              const SizedBox(height: 10),
                              Text(
                                _source == 'own'
                                    ? 'Your recipes are read with your own keys: you pay your AI yourself, and no daily limit '
                                        "from the admin applies. Your keys are kept on this server and only you can change them."
                                    : _serverLine,
                                style: theme.textTheme.bodySmall,
                              ),
                            ],
                          ),
                  ),
                ),
                if (showCards)
                SliverPadding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  sliver: SliverReorderableList(
                    itemCount: _providers.length,
                    onReorderItem: _reorder,
                    proxyDecorator: _lifted,
                    itemBuilder: (context, i) => AiProviderCard(
                      key: ValueKey('ai-${_providers[i].kind}'),
                      provider: _providers[i],
                      position: i + 1,
                      firstOn: _providers.indexWhere((p) => p.enabled && p.ready) == i,
                      onSettings: _onSettings,
                    ),
                  ),
                ),
                if (admin)
                SliverPadding(
                  padding: const EdgeInsets.fromLTRB(20, 12, 20, 40),
                  sliver: SliverList.list(
                    children: [
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        value: _transcribe,
                        activeThumbColor: Palette.saffron,
                        onChanged: (value) => _saveListening(transcribe: value),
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
                          onSelectionChanged: (value) => _saveListening(whisper: value.first),
                        ),
                      ],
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
                ),
              ],
            ),
    );
  }
}
