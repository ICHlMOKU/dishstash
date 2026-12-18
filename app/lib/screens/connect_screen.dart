import 'package:material_ui/material_ui.dart';

import '../state/app_state.dart';
import '../theme.dart';
import 'incoming.dart';

/// First run: connect to the server on Unraid, then sign in, create the first account,
/// or join with an invite link.
class ConnectScreen extends StatefulWidget {
  const ConnectScreen({super.key});

  @override
  State<ConnectScreen> createState() => _ConnectScreenState();
}

enum _Mode { signIn, setup, join }

class _ConnectScreenState extends State<ConnectScreen> {
  final _server = TextEditingController();
  final _name = TextEditingController();
  final _username = TextEditingController();
  final _password = TextEditingController();
  final _setupCode = TextEditingController();
  bool _busy = false;
  bool _checked = false;
  bool _serverOk = false;
  bool _testing = false;

  /// What the Test button found for the address in the box; cleared when the address changes.
  ServerCheck? _check;
  _Mode _mode = _Mode.signIn;
  String? _invite;
  String? _error;

  @override
  void initState() {
    super.initState();
    // after the first frame: reading a shared link can change the app's state, which can't happen mid-build
    WidgetsBinding.instance.addPostFrameCallback((_) => _readLink());
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // an invite link can arrive while this screen is open
    final link = IncomingLink.parse(AppScope.of(context).pendingIncoming ?? '');
    if (_checked && link != null && link.kind == 'join' && link.code != _invite) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _readLink());
    }
  }

  void _readLink() {
    if (!mounted) return;
    _checked = true;
    final state = AppScope.read(context);
    final link = IncomingLink.parse(state.pendingIncoming ?? '');
    if (link != null && link.server != null) state.setServerFromLink(link.server!);
    setState(() {
      if (link != null && link.kind == 'join') {
        _invite = link.code;
        _mode = _Mode.join;
      }
      _server.text = state.server ?? '';
    });
    if (state.server != null) _probe(state.server!);
  }

  @override
  void dispose() {
    _server.dispose();
    _name.dispose();
    _username.dispose();
    _password.dispose();
    _setupCode.dispose();
    super.dispose();
  }

  Future<void> _test() async {
    FocusScope.of(context).unfocus();
    final state = AppScope.read(context);
    setState(() {
      _testing = true;
      _check = null;
      _error = null;
    });
    try {
      final check = await state.checkServer(_server.text);
      if (mounted) setState(() => _check = check);
    } finally {
      if (mounted) setState(() => _testing = false);
    }
  }

  Future<void> _probe(String address) async {
    setState(() {
      _busy = true;
      _check = null;
      _error = null;
    });
    try {
      final setupNeeded = await AppScope.read(context).connect(address);
      if (!mounted) return;
      setState(() {
        _serverOk = true;
        if (setupNeeded) {
          _mode = _Mode.setup;
        } else if (_mode == _Mode.setup) {
          _mode = _Mode.signIn;
        }
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _submitAccount() async {
    final state = AppScope.read(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      switch (_mode) {
        case _Mode.signIn:
          await state.login(_username.text, _password.text);
        case _Mode.setup:
          await state.setupFirstAccount(_username.text, _password.text, _name.text, _setupCode.text);
        case _Mode.join:
          await state.register(_username.text, _password.text, _name.text, _invite ?? '');
          // the invite is used up; nothing left to handle for it
          final pending = IncomingLink.parse(state.pendingIncoming ?? '');
          if (pending != null && pending.kind == 'join') state.takeIncoming();
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final theme = Theme.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 460),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(24, 48, 24, 32),
              children: [
                Align(
                  alignment: Alignment.centerLeft,
                  child: Image.asset('assets/icon.png', width: 72, height: 72, semanticLabel: 'Dishstash'),
                ),
                const SizedBox(height: 22),
                Text('Dishstash', style: theme.textTheme.displaySmall),
                const SizedBox(height: 8),
                Text(
                  'Every recipe you save from Instagram, TikTok and the web, in one place.',
                  style: theme.textTheme.bodyLarge?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                ),
                const SizedBox(height: 32),
                if (state.server == null || !_serverOk) ..._serverStep(theme) else ..._accountStep(theme, state),
                if (_error != null) ...[
                  const SizedBox(height: 16),
                  Text(_error!, style: theme.textTheme.bodyMedium?.copyWith(color: Palette.pomegranate)),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }

  List<Widget> _serverStep(ThemeData theme) {
    final working = _busy || _testing;
    return [
      Text('Your server', style: theme.textTheme.titleMedium),
      const SizedBox(height: 6),
      Text(
        'The address of Dishstash on your server, for example recipes.yourdomain.com or 192.168.1.20:8484.',
        style: theme.textTheme.bodySmall,
      ),
      const SizedBox(height: 12),
      TextField(
        controller: _server,
        keyboardType: TextInputType.url,
        autocorrect: false,
        textInputAction: TextInputAction.go,
        decoration: fieldDecoration(context, hint: 'recipes.yourdomain.com', prefix: const Icon(Icons.dns_outlined)),
        onChanged: (_) {
          if (_check != null) setState(() => _check = null);
        },
        onSubmitted: (_) => _probe(_server.text),
      ),
      if (_check != null) _checkLine(theme, _check!),
      const SizedBox(height: 16),
      Row(
        children: [
          Expanded(
            child: FilledButton.tonalIcon(
              key: const ValueKey('test-server'),
              onPressed: working ? null : _test,
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
              icon: _testing
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Icon(Icons.wifi_tethering_rounded),
              label: Text(_testing ? 'Testing…' : 'Test'),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: FilledButton(
              onPressed: working ? null : () => _probe(_server.text),
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
              child: _busy ? const _Spinner() : const Text('Connect'),
            ),
          ),
        ],
      ),
    ];
  }

  /// Green with the version when Dishstash answered, red with what's wrong when it didn't.
  Widget _checkLine(ThemeData theme, ServerCheck check) {
    final good = theme.brightness == Brightness.dark ? const Color(0xFF8FD18F) : const Color(0xFF2E7D32);
    final color = check.ok ? good : Palette.pomegranate;
    final String text;
    if (check.ok) {
      text = check.version.isEmpty ? 'Dishstash found at ${check.address}' : 'Dishstash ${check.version} found at ${check.address}';
    } else {
      text = check.problem!;
    }
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(check.ok ? Icons.check_circle_rounded : Icons.error_outline_rounded, color: color, size: 20),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  text,
                  style: theme.textTheme.bodyMedium?.copyWith(color: color, fontWeight: check.ok ? FontWeight.w700 : null),
                ),
                if (check.ok && check.unencrypted)
                  Text(
                    'Not encrypted (http): use this address only on your home Wi-Fi.',
                    key: const ValueKey('unencrypted'),
                    style: theme.textTheme.bodySmall?.copyWith(color: Palette.pomegranate),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  List<Widget> _accountStep(ThemeData theme, AppState state) {
    final heading = switch (_mode) {
      _Mode.signIn => 'Sign in',
      _Mode.setup => 'Create your account',
      _Mode.join => 'Create an account to join',
    };
    final note = switch (_mode) {
      _Mode.signIn => 'Connected to ${state.server}',
      _Mode.setup => 'This server is new. Your account will be the admin, so you can add people and set up smart import. '
          "Type the setup code from the server's log (on Unraid: the dishstash container's log icon), or from "
          'setup-code.txt in its data folder.',
      _Mode.join => 'Someone shared recipes with you. Make an account on their server to see them.',
    };
    return [
      Text(heading, style: theme.textTheme.titleLarge),
      const SizedBox(height: 6),
      Text(note, style: theme.textTheme.bodySmall),
      const SizedBox(height: 16),
      if (_mode == _Mode.setup) ...[
        TextField(
          key: const ValueKey('setup-code'),
          controller: _setupCode,
          autocorrect: false,
          textCapitalization: TextCapitalization.characters,
          decoration: fieldDecoration(context, label: 'Setup code', hint: 'ABCD-EFGH', prefix: const Icon(Icons.key_outlined)),
        ),
        const SizedBox(height: 12),
      ],
      if (_mode != _Mode.signIn) ...[
        TextField(
          controller: _name,
          textCapitalization: TextCapitalization.words,
          decoration: fieldDecoration(context, label: 'Your name', prefix: const Icon(Icons.person_outline)),
        ),
        const SizedBox(height: 12),
      ],
      TextField(
        controller: _username,
        autocorrect: false,
        decoration: fieldDecoration(context, label: 'Username', prefix: const Icon(Icons.alternate_email)),
      ),
      const SizedBox(height: 12),
      TextField(
        controller: _password,
        obscureText: true,
        textInputAction: TextInputAction.done,
        decoration: fieldDecoration(context, label: 'Password', prefix: const Icon(Icons.lock_outline)),
        onSubmitted: (_) => _submitAccount(),
      ),
      const SizedBox(height: 18),
      FilledButton(
        onPressed: _busy ? null : _submitAccount,
        style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
        child: _busy ? const _Spinner() : Text(_mode == _Mode.signIn ? 'Sign in' : 'Create account'),
      ),
      const SizedBox(height: 8),
      if (_invite != null)
        TextButton(
          onPressed: () => setState(() => _mode = _mode == _Mode.join ? _Mode.signIn : _Mode.join),
          child: Text(_mode == _Mode.join ? 'I already have an account' : 'Create a new account instead'),
        ),
      TextButton(
        onPressed: _busy
            ? null
            : () async {
                await state.changeServer();
                if (!mounted) return;
                setState(() {
                  _server.text = '';
                  _serverOk = false;
                  _check = null;
                  _error = null;
                });
              },
        child: const Text('Use a different server'),
      ),
    ];
  }
}

class _Spinner extends StatelessWidget {
  const _Spinner();

  @override
  Widget build(BuildContext context) {
    return const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5, color: Palette.onSaffron));
  }
}
