import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/limits.dart';
import '../widgets/common.dart';
import 'guide_screen.dart';
import 'usage_screen.dart';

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
    final password = await askText(context, title: 'New password for ${person.displayName}', action: 'Set password', hint: 'At least 6 characters', secret: true);
    if (password == null) return;
    try {
      await api.put('/api/users/${person.id}/password', {'password': password});
      if (mounted) showMessage(context, 'Password changed. Tell ${person.displayName} the new one.');
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _setLimits(Member person) async {
    final api = AppScope.read(context).api;
    final limits = await openSheet<Map<String, Object?>>(context, (_) => _LimitsSheet(person: person));
    if (limits == null) return;
    try {
      await api.put('/api/users/${person.id}/limits', limits);
      await _load();
      if (mounted) showMessage(context, 'Limits saved for ${person.displayName}.');
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  void _choose(String value, Member person) {
    switch (value) {
      case 'limits':
        _setLimits(person);
      case 'password':
        _resetPassword(person);
      case 'usage':
        Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => UsageScreen(person: person.id)));
      case 'delete':
        _delete(person);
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
      appBar: AppBar(
        title: Text('People', style: theme.textTheme.titleLarge),
        actions: const [GuideButton('People')],
      ),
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
                    key: ValueKey('person-${person.username}'),
                    leading: Avatar(person.displayName),
                    title: Text(person.isYou ? '${person.displayName} (you)' : person.displayName),
                    isThreeLine: true,
                    subtitle: Text(
                      '@${person.username}  ·  ${person.recipeCount} recipes${person.isAdmin ? '  ·  admin' : ''}\n${usageLine(person)}',
                    ),
                    onTap: person.isAdmin ? null : () => _setLimits(person),
                    trailing: person.isYou
                        ? null
                        : PopupMenuButton<String>(
                            key: ValueKey('menu-${person.username}'),
                            onSelected: (value) => _choose(value, person),
                            itemBuilder: (_) => [
                              const PopupMenuItem(value: 'usage', child: Text('AI usage')),
                              if (!person.isAdmin) const PopupMenuItem(value: 'limits', child: Text('Set limits')),
                              const PopupMenuItem(value: 'password', child: Text('Set a new password')),
                              const PopupMenuItem(value: 'delete', child: Text('Delete account')),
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
              PasswordField(controller: _password, label: 'Password', hint: 'At least 6 characters'),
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

/// The admin's limits for one person: AI uses a day and room for videos and photos. Empty is no limit.
class _LimitsSheet extends StatefulWidget {
  const _LimitsSheet({required this.person});

  final Member person;

  @override
  State<_LimitsSheet> createState() => _LimitsSheetState();
}

class _LimitsSheetState extends State<_LimitsSheet> {
  late final _ai = TextEditingController(text: widget.person.aiDailyLimit?.toString() ?? '');
  late final _storage = TextEditingController(text: storageFieldText(widget.person.storageLimitMb));
  late bool _aiAllowed = widget.person.aiAllowed;
  String? _aiProblem;
  String? _storageProblem;

  @override
  void dispose() {
    _ai.dispose();
    _storage.dispose();
    super.dispose();
  }

  void _save() {
    final ai = readAiLimit(_ai.text);
    final storage = readStorageLimitMb(_storage.text);
    setState(() {
      _aiProblem = ai == -1 ? 'Type a whole number, or leave it empty for no limit' : null;
      _storageProblem = storage == -1 ? 'Type a number of GB, like 1 or 0.5, or leave it empty' : null;
    });
    if (ai == -1 || storage == -1) return;
    Navigator.pop(context, {'ai_daily_limit': ai, 'storage_limit_mb': storage, 'ai_allowed': _aiAllowed});
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final person = widget.person;
    return SafeArea(
      child: Padding(
        padding: EdgeInsets.fromLTRB(20, 0, 20, 16 + MediaQuery.viewInsetsOf(context).bottom),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Limits for ${person.displayName}', style: theme.textTheme.headlineSmall),
              const SizedBox(height: 6),
              Text('Now: ${usageLine(person)}', style: theme.textTheme.bodySmall),
              const SizedBox(height: 8),
              SwitchListTile(
                key: const ValueKey('limit-ai-allowed'),
                contentPadding: EdgeInsets.zero,
                value: _aiAllowed,
                activeThumbColor: Palette.saffron,
                onChanged: (value) => setState(() => _aiAllowed = value),
                title: const Text('Can use my AI'),
                subtitle: Text(_aiAllowed
                    ? 'Their recipes are read by your AI, with your keys.'
                    : 'Off: their recipes are read without AI, unless they add their own keys.'),
              ),
              const SizedBox(height: 8),
              TextField(
                key: const ValueKey('limit-ai'),
                enabled: _aiAllowed,
                controller: _ai,
                keyboardType: TextInputType.number,
                decoration: fieldDecoration(context, label: 'AI uses per day', hint: 'No limit').copyWith(errorText: _aiProblem),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(4, 6, 4, 0),
                child: Text(
                  'One use is one recipe read by the AI, one nutrition estimate or one Make it cheaper. '
                  'Over the limit, recipes are still saved but read without AI. It starts again at midnight. '
                  "It's only for your AI: on their own keys they aren't limited.",
                  style: theme.textTheme.bodySmall,
                ),
              ),
              const SizedBox(height: 16),
              TextField(
                key: const ValueKey('limit-storage'),
                controller: _storage,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: fieldDecoration(context, label: 'Storage in GB', hint: 'No limit').copyWith(errorText: _storageProblem),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(4, 6, 4, 0),
                child: Text(
                  'Counts their recipe videos and photos. When it is full, new recipes are still saved, without their video.',
                  style: theme.textTheme.bodySmall,
                ),
              ),
              const SizedBox(height: 20),
              FilledButton(
                key: const ValueKey('save-limits'),
                style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
                onPressed: _save,
                child: const Text('Save limits'),
              ),
              const SizedBox(height: 8),
              TextButton(
                key: const ValueKey('no-limits'),
                onPressed: () => Navigator.pop(context, <String, Object?>{'ai_daily_limit': null, 'storage_limit_mb': null, 'ai_allowed': true}),
                child: const Text('No limits'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
