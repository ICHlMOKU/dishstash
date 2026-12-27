import 'package:material_ui/material_ui.dart';

import '../api/api.dart';
import '../state/app_state.dart';
import '../theme.dart';
import 'common.dart';

/// "Always at home": what stays off the grocery lists and never counts as missing.
Future<void> showPantry(BuildContext context) => openSheet<void>(context, (_) => const _PantrySheet());

class _PantrySheet extends StatefulWidget {
  const _PantrySheet();

  @override
  State<_PantrySheet> createState() => _PantrySheetState();
}

class _PantrySheetState extends State<_PantrySheet> {
  static const _common = [
    'Salt', 'Pepper', 'Oil', 'Water', 'Sugar', 'Flour', 'Garlic', 'Onion', 'Butter', 'Rice', 'Pasta', 'Vinegar', 'Soy sauce', 'Cumin', 'Paprika',
    'Turmeric', 'Cinnamon',
  ];

  final _input = TextEditingController();
  List<String>? _foods;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _input.dispose();
    super.dispose();
  }

  static List<String> _read(Object? answer) => [for (final food in (answer! as Map)['foods'] as List) '$food'];

  Future<void> _load() async {
    try {
      final foods = _read(await AppScope.read(context).api.get('/api/me/pantry'));
      if (mounted) setState(() => _foods = foods);
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e is ApiException && e.status == 404 ? 'Your Dishstash server needs an update for this.' : '$e');
    }
  }

  Future<void> _save(List<String> next) async {
    final before = _foods;
    setState(() => _foods = next);
    try {
      final foods = _read(await AppScope.read(context).api.put('/api/me/pantry', {'foods': next}));
      if (mounted) setState(() => _foods = foods);
    } catch (e) {
      if (!mounted) return;
      setState(() => _foods = before);
      showError(context, e);
    }
  }

  void _add(String text) {
    if (text.trim().isEmpty || _foods == null) return;
    _input.clear();
    _save([..._foods!, text.trim()]);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final foods = _foods;
    final rest = [
      for (final food in _common)
        if (!(foods ?? const []).any((f) => f.toLowerCase() == food.toLowerCase())) food,
    ];
    return SafeArea(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Always at home', style: theme.textTheme.headlineSmall),
            const SizedBox(height: 8),
            Text(
              'These stay off your grocery list when you add a recipe or a whole week, and never count as missing. An ingredient you tick yourself still goes on.',
              style: theme.textTheme.bodyMedium?.copyWith(color: scheme.onSurfaceVariant),
            ),
            const SizedBox(height: 16),
            if (_error != null)
              Text(_error!, style: theme.textTheme.bodyLarge)
            else if (foods == null)
              const Center(child: Padding(padding: EdgeInsets.all(24), child: CircularProgressIndicator()))
            else ...[
              TextField(
                key: const ValueKey('pantry-add'),
                controller: _input,
                textInputAction: TextInputAction.done,
                textCapitalization: TextCapitalization.sentences,
                onSubmitted: _add,
                decoration: fieldDecoration(
                  context,
                  hint: 'Rice, soy sauce',
                  suffix: IconButton(icon: const Icon(Icons.add), tooltip: 'Add', onPressed: () => _add(_input.text)),
                ),
              ),
              const SizedBox(height: 14),
              if (foods.isEmpty)
                Text('Nothing yet, so every ingredient goes on the list.', style: theme.textTheme.bodySmall)
              else
                Wrap(
                  spacing: 8,
                  runSpacing: 4,
                  children: [
                    for (final food in foods)
                      InputChip(
                        key: ValueKey('pantry-$food'),
                        backgroundColor: scheme.onSurface,
                        label: Text(food, style: TextStyle(color: scheme.surface)),
                        deleteIconColor: scheme.surface,
                        deleteButtonTooltipMessage: 'Take $food off',
                        onDeleted: () => _save([for (final f in foods) if (f != food) f]),
                      ),
                  ],
                ),
              if (rest.isNotEmpty) ...[
                const SizedBox(height: 20),
                Text('Tap what you always have', style: theme.textTheme.titleMedium),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 4,
                  children: [
                    for (final food in rest)
                      ActionChip(avatar: const Icon(Icons.add, size: 18), label: Text(food), onPressed: () => _save([...foods, food])),
                  ],
                ),
              ],
            ],
          ],
        ),
      ),
    );
  }
}
