import 'package:material_ui/material_ui.dart';

import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// The first sign-in with a password the admin made (or reset): choose your own before anything else.
class NewPasswordScreen extends StatefulWidget {
  const NewPasswordScreen({super.key});

  @override
  State<NewPasswordScreen> createState() => _NewPasswordScreenState();
}

class _NewPasswordScreenState extends State<NewPasswordScreen> {
  final _given = TextEditingController();
  final _next = TextEditingController();
  final _again = TextEditingController();
  String? _problem;
  bool _busy = false;

  @override
  void dispose() {
    _given.dispose();
    _next.dispose();
    _again.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    String? problem;
    if (_given.text.isEmpty) {
      problem = 'Type the password you were given.';
    } else if (_next.text.length < 6) {
      problem = 'Your new password needs at least 6 characters.';
    } else if (_next.text != _again.text) {
      problem = "The two new passwords aren't the same.";
    } else if (_next.text == _given.text) {
      problem = "Choose a password that's different from the one you were given.";
    }
    setState(() => _problem = problem);
    if (problem != null) return;
    final state = AppScope.read(context);
    setState(() => _busy = true);
    try {
      await state.api.put('/api/me/password', {'current_password': _given.text, 'new_password': _next.text});
      await state.refreshStatus();
    } catch (e) {
      if (mounted) setState(() => _problem = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final state = AppScope.of(context);
    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(24, 32, 24, 24),
          children: [
            Text('Choose your own password', style: theme.textTheme.headlineMedium),
            const SizedBox(height: 10),
            Text(
              'Hi ${state.user?.displayName ?? ''}. The password you signed in with was made for you. '
              'Pick one only you know; you will use it from now on.',
              style: theme.textTheme.bodyLarge,
            ),
            const SizedBox(height: 24),
            TextField(
              key: const ValueKey('given-password'),
              controller: _given,
              obscureText: true,
              autocorrect: false,
              decoration: fieldDecoration(context, label: 'The password you were given'),
            ),
            const SizedBox(height: 12),
            TextField(
              key: const ValueKey('new-password'),
              controller: _next,
              obscureText: true,
              autocorrect: false,
              decoration: fieldDecoration(context, label: 'New password', hint: 'At least 6 characters'),
            ),
            const SizedBox(height: 12),
            TextField(
              key: const ValueKey('new-password-again'),
              controller: _again,
              obscureText: true,
              autocorrect: false,
              decoration: fieldDecoration(context, label: 'New password again'),
              onSubmitted: (_) => _save(),
            ),
            if (_problem != null) ...[
              const SizedBox(height: 12),
              Text(_problem!, key: const ValueKey('password-problem'), style: TextStyle(color: theme.colorScheme.error)),
            ],
            const SizedBox(height: 20),
            FilledButton(
              key: const ValueKey('save-password'),
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
              onPressed: _busy ? null : _save,
              child: Text(_busy ? 'Saving…' : 'Save my password'),
            ),
            const SizedBox(height: 8),
            TextButton(onPressed: _busy ? null : () => state.signOut(), child: const Text('Sign out')),
          ],
        ),
      ),
    );
  }
}
