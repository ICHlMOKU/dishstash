import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// Admin: everyone with an account on this server.
class PeopleScreen extends StatefulWidget {
  const PeopleScreen({super.key});

  @override
  State<PeopleScreen> createState() => _PeopleScreenState();
}

class _PeopleScreenState extends State<PeopleScreen> {
  List<Member>? _people;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/users');
      if (mounted) setState(() => _people = listOf(data, Member.fromJson));
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _add() async {
    final api = AppScope.read(context).api;
    final result = await openSheet<Map<String, String>>(context, (_) => const _NewPersonSheet());
    if (result == null) return;
    try {
      await api.post('/api/users', result);
      await _load();
      if (mounted) showMessage(context, '${result['display_name']} can now sign in as ${result['username']}.');
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _resetPassword(Member person) async {
    final api = AppScope.read(context).api;
    final password = await askText(context, title: 'New password for ${person.displayName}', action: 'Set password', hint: 'At least 6 characters');
    if (password == null) return;
    try {
      await api.put('/api/users/${person.id}/password', {'password': password});
      if (mounted) showMessage(context, 'Password changed. Tell ${person.displayName} the new one.');
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _delete(Member person) async {
    final api = AppScope.read(context).api;
    final sure = await confirm(
      context,
      title: 'Delete ${person.displayName}?',
      message: 'Their account, recipes, folders and lists are deleted for good.',
      action: 'Delete',
      danger: true,
    );
    if (!sure) return;
    try {
      await api.delete('/api/users/${person.id}');
      await _load();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final people = _people;
    return Scaffold(
      appBar: AppBar(title: Text('People', style: theme.textTheme.titleLarge)),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _add,
        backgroundColor: Palette.saffron,
        foregroundColor: Palette.onSaffron,
        icon: const Icon(Icons.person_add_alt),
        label: const Text('Add person'),
      ),
      body: people == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.only(bottom: 96),
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 4, 20, 12),
                  child: Text(
                    'People can also join by tapping an invite link to a folder or grocery list you share.',
                    style: theme.textTheme.bodySmall,
                  ),
                ),
                for (final person in people)
                  ListTile(
                    leading: Avatar(person.displayName),
                    title: Text(person.isYou ? '${person.displayName} (you)' : person.displayName),
                    subtitle: Text('@${person.username}  ·  ${person.recipeCount} recipes${person.isAdmin ? '  ·  admin' : ''}'),
                    trailing: person.isYou
                        ? null
                        : PopupMenuButton<String>(
                            onSelected: (value) => value == 'password' ? _resetPassword(person) : _delete(person),
                            itemBuilder: (_) => const [
                              PopupMenuItem(value: 'password', child: Text('Set a new password')),
                              PopupMenuItem(value: 'delete', child: Text('Delete account')),
                            ],
                          ),
                  ),
              ],
            ),
    );
  }
}

class _NewPersonSheet extends StatefulWidget {
  const _NewPersonSheet();

  @override
  State<_NewPersonSheet> createState() => _NewPersonSheetState();
}

class _NewPersonSheetState extends State<_NewPersonSheet> {
  final _name = TextEditingController();
  final _username = TextEditingController();
  final _password = TextEditingController();

  @override
  void dispose() {
    _name.dispose();
    _username.dispose();
    _password.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return SafeArea(
      child: Padding(
        padding: EdgeInsets.fromLTRB(20, 0, 20, 16 + MediaQuery.viewInsetsOf(context).bottom),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Add a person', style: theme.textTheme.headlineSmall),
              const SizedBox(height: 16),
              TextField(controller: _name, textCapitalization: TextCapitalization.words, decoration: fieldDecoration(context, label: 'Name')),
              const SizedBox(height: 12),
              TextField(controller: _username, autocorrect: false, decoration: fieldDecoration(context, label: 'Username')),
              const SizedBox(height: 12),
              TextField(controller: _password, decoration: fieldDecoration(context, label: 'Password', hint: 'At least 6 characters')),
              const SizedBox(height: 20),
              FilledButton(
                style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
                onPressed: () {
                  if (_username.text.trim().isEmpty || _password.text.isEmpty) return;
                  Navigator.pop(context, {
                    'display_name': _name.text.trim().isEmpty ? _username.text.trim() : _name.text.trim(),
                    'username': _username.text.trim(),
                    'password': _password.text,
                  });
                },
                child: const Text('Add person'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
