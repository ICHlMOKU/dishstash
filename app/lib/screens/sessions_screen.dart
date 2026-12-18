import 'package:material_ui/material_ui.dart';

import '../state/app_state.dart';
import '../widgets/common.dart';

/// The phones (and browsers) signed in to your account: see them, and sign out any you don't recognise.
class SessionsScreen extends StatefulWidget {
  const SessionsScreen({super.key});

  @override
  State<SessionsScreen> createState() => _SessionsScreenState();
}

class _SessionsScreenState extends State<SessionsScreen> {
  List<Map<String, dynamic>>? _sessions;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  void _show(Object? data) {
    setState(() => _sessions = (data as List? ?? const []).whereType<Map>().map(Map<String, dynamic>.from).toList());
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/me/sessions');
      if (mounted) _show(data);
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _signOut(Map<String, dynamic> session) async {
    try {
      final data = await AppScope.read(context).api.delete('/api/me/sessions/${session['id']}');
      if (mounted) _show(data);
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _signOutOthers() async {
    final sure = await confirm(
      context,
      title: 'Sign out everywhere else?',
      message: 'Every other phone and browser signed in to your account is signed out. This phone stays signed in.',
      action: 'Sign out others',
      danger: true,
    );
    if (!sure || !mounted) return;
    try {
      final data = await AppScope.read(context).api.delete('/api/me/sessions');
      if (mounted) _show(data);
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  static String _day(Object? stamp) {
    final text = (stamp ?? '').toString();
    return text.length >= 10 ? text.substring(0, 10) : text;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final sessions = _sessions;
    return Scaffold(
      appBar: AppBar(title: Text('Signed-in phones', style: theme.textTheme.titleLarge)),
      body: sessions == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
              children: [
                Text(
                  'Each phone stays signed in while it is used, for up to 6 months, then signs in again. '
                  'Not used for 2 months, it is signed out.',
                  style: theme.textTheme.bodyMedium,
                ),
                const SizedBox(height: 12),
                for (final session in sessions)
                  ListTile(
                    key: ValueKey('session-${session['id']}'),
                    contentPadding: EdgeInsets.zero,
                    leading: Icon(session['this_one'] == true ? Icons.smartphone : Icons.devices_other_outlined),
                    title: Text('${session['device']}${session['this_one'] == true ? '  (this phone)' : ''}'),
                    subtitle: Text('Signed in ${_day(session['signed_in'])}  ·  last used ${_day(session['last_used'])}'),
                    trailing: session['this_one'] == true
                        ? null
                        : TextButton(onPressed: () => _signOut(session), child: const Text('Sign out')),
                  ),
                if (sessions.length > 1) ...[
                  const SizedBox(height: 12),
                  OutlinedButton(
                    key: const ValueKey('sign-out-others'),
                    onPressed: _signOutOthers,
                    child: const Text('Sign out everywhere else'),
                  ),
                ],
              ],
            ),
    );
  }
}
