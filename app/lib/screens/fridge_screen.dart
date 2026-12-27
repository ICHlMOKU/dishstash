import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';
import '../widgets/pantry_sheet.dart';
import 'recipe_screen.dart';

/// What can I cook? Type what's at home, and see which of your recipes use it and what they still need.
class FridgeScreen extends StatefulWidget {
  const FridgeScreen({super.key});

  @override
  State<FridgeScreen> createState() => _FridgeScreenState();
}

class _FridgeScreenState extends State<FridgeScreen> {
  final _input = TextEditingController();
  final _focus = FocusNode();
  final List<String> _have = [];
  List<Cookable>? _found;
  String? _error;
  bool _busy = false;
  int _asked = 0;

  static const _common = [
    'chicken', 'ground beef', 'eggs', 'rice', 'pasta', 'potatoes', 'onions', 'garlic', 'tomatoes', 'cheese', 'yoghurt', 'milk',
    'carrots', 'mushrooms', 'spinach', 'fish', 'chickpeas', 'lentils', 'lemon', 'bread',
  ];

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _start());
  }

  @override
  void dispose() {
    _input.dispose();
    _focus.dispose();
    super.dispose();
  }

  /// What was at home last time is a better start than an empty page.
  Future<void> _start() async {
    final prefs = await SharedPreferences.getInstance();
    final last = prefs.getStringList('at_home') ?? const [];
    if (!mounted || last.isEmpty || _have.isNotEmpty) return;
    setState(() => _have.addAll(last));
    await _look();
  }

  Future<void> _add(String text) async {
    final foods = text.split(RegExp(r'[,،;\n]|\s+and\s+')).map((t) => t.trim()).where((t) => t.isNotEmpty);
    setState(() {
      for (final food in foods) {
        if (!_have.any((h) => h.toLowerCase() == food.toLowerCase())) _have.add(food);
      }
    });
    _input.clear();
    await _changed();
  }

  Future<void> _remove(String food) async {
    setState(() => _have.remove(food));
    await _changed();
  }

  Future<void> _changed() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setStringList('at_home', _have);
    await _look();
  }

  Future<void> _look() async {
    if (!mounted) return;
    final asked = ++_asked;
    if (_have.isEmpty) {
      setState(() {
        _found = null;
        _error = null;
        _busy = false;
      });
      return;
    }
    setState(() => _busy = true);
    try {
      final data = await AppScope.read(context).api.post('/api/recipes/cookable', {'have': _have}) as Map;
      if (!mounted || asked != _asked) return; // something was added meanwhile: that answer counts
      setState(() {
        _found = listOf(data['recipes'], Cookable.fromJson);
        _error = null;
        _busy = false;
      });
    } catch (e) {
      if (!mounted || asked != _asked) return;
      setState(() {
        _error = '$e';
        _busy = false;
      });
    }
  }

  Future<void> _buyMissing(Cookable found) async {
    final api = AppScope.read(context).api;
    try {
      final lists = listOf(await api.get('/api/lists'), GroceryListSummary.fromJson);
      if (lists.isEmpty) return;
      final prefs = await SharedPreferences.getInstance();
      final current = prefs.getInt('grocery_list');
      final list = lists.firstWhere((l) => l.id == current, orElse: () => lists.first);
      final result = await api.post('/api/lists/${list.id}/recipes', {
        'recipe_id': found.recipe.id,
        'indexes': found.missingIndexes,
      }) as Map;
      final added = result['added'] as int? ?? 0;
      if (mounted) showMessage(context, 'Added ${added == 1 ? '1 item' : '$added items'} to ${list.name}.');
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final found = _found;
    final suggestions = _common.where((c) => !_have.any((h) => h.toLowerCase() == c)).take(12).toList();
    return Scaffold(
      appBar: AppBar(
        title: const Text('What can I cook?'),
        actions: [
          IconButton(
            key: const ValueKey('pantry'),
            tooltip: 'Always at home',
            icon: const Icon(Icons.home_outlined),
            onPressed: () async {
              await showPantry(context);
              await _look();
            },
          ),
          const SizedBox(width: 8),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 32),
        children: [
          TextField(
            key: const ValueKey('at-home'),
            controller: _input,
            focusNode: _focus,
            textInputAction: TextInputAction.done,
            onSubmitted: (text) {
              _add(text);
              _focus.requestFocus();
            },
            decoration: fieldDecoration(
              context,
              hint: 'What do you have? chicken, rice…',
              prefix: const Icon(Icons.kitchen_outlined),
              suffix: IconButton(icon: const Icon(Icons.add), tooltip: 'Add', onPressed: () => _add(_input.text)),
            ),
          ),
          const SizedBox(height: 12),
          if (_have.isNotEmpty)
            Wrap(
              spacing: 8,
              runSpacing: 4,
              children: [for (final food in _have) InputChip(label: Text(food), onDeleted: () => _remove(food))],
            ),
          if (found == null || _have.length < 3) ...[
            const SizedBox(height: 8),
            Text('Tap what you have', style: theme.textTheme.bodySmall),
            const SizedBox(height: 6),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              children: [
                for (final food in suggestions)
                  ActionChip(avatar: const Icon(Icons.add, size: 18), label: Text(food), onPressed: () => _add(food)),
              ],
            ),
          ],
          const SizedBox(height: 12),
          if (_busy) const LinearProgressIndicator(),
          if (_error != null)
            EmptyState(
              icon: Icons.cloud_off_outlined,
              title: "Can't look right now",
              message: _error!,
              action: OutlinedButton(onPressed: _look, child: const Text('Try again')),
            )
          else if (found != null && found.isEmpty && !_busy)
            const EmptyState(
              icon: Icons.search_off,
              title: 'None of your recipes use that',
              message: 'Add more of what you have, or save more recipes.',
            )
          else if (found != null) ...[
            for (final cookable in found) _row(theme, cookable),
            const SizedBox(height: 8),
            Text("What you always have at home isn't counted as missing.", style: theme.textTheme.bodySmall),
          ],
        ],
      ),
    );
  }

  Widget _row(ThemeData theme, Cookable cookable) {
    final scheme = theme.colorScheme;
    final missing = cookable.missing;
    final ready = missing.isEmpty;
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Material(
        color: scheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(20),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: cookable.recipe.id))),
          child: Padding(
            padding: const EdgeInsets.all(10),
            child: Row(
              children: [
                ClipRRect(
                  borderRadius: BorderRadius.circular(14),
                  child: SizedBox(width: 72, height: 72, child: NetImage(cookable.recipe.image)),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(cookable.recipe.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleMedium),
                      const SizedBox(height: 4),
                      Text(
                        ready ? 'You have everything' : 'Missing ${missing.length}: ${missing.join(', ')}',
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: ready ? Palette.pistachio : scheme.onSurfaceVariant,
                          fontWeight: ready ? FontWeight.w700 : null,
                        ),
                      ),
                    ],
                  ),
                ),
                if (!ready)
                  IconButton(
                    tooltip: "Add what's missing to groceries",
                    icon: const Icon(Icons.add_shopping_cart_outlined),
                    onPressed: () => _buyMissing(cookable),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
