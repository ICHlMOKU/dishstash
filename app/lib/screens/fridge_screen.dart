import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/eating.dart';
import '../util/evening.dart';
import '../util/format.dart';
import '../widgets/common.dart';
import '../widgets/evening_sheet.dart';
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
  final List<HomeFood> _have = [];
  bool _loaded = false;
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

  /// What is at home is kept with the account: the same on every phone and in the browser.
  Future<void> _start() async {
    final api = AppScope.read(context).api;
    try {
      var food = listOf((await api.get('/api/me/food') as Map)['food'], HomeFood.fromJson);
      // older versions kept it on this phone only
      final prefs = await SharedPreferences.getInstance();
      final before = prefs.getStringList('at_home') ?? const [];
      if (before.isNotEmpty) {
        if (food.isEmpty) food = await _put(api, [for (final name in before) HomeFood(name)]);
        await prefs.remove('at_home');
      }
      if (!mounted) return;
      setState(() {
        _loaded = true;
        _error = null;
        _have
          ..clear()
          ..addAll(food);
      });
      await _look();
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    }
  }

  static Future<List<HomeFood>> _put(Api api, List<HomeFood> food) async =>
      listOf((await api.put('/api/me/food', {'food': [for (final item in food) item.toJson()]}) as Map)['food'], HomeFood.fromJson);

  /// Shows [next] at once, and goes back to what the server has when it couldn't be saved.
  Future<void> _save(List<HomeFood> next) async {
    final api = AppScope.read(context).api;
    final before = [..._have];
    setState(() => _have
      ..clear()
      ..addAll(next));
    try {
      await _put(api, next);
    } catch (e) {
      if (!mounted) return;
      setState(() => _have
        ..clear()
        ..addAll(before));
      showError(context, e);
      return;
    }
    unawaited(EveningReminder.instance.refresh(api)); // it also says what goes off tomorrow
    await _look();
  }

  Future<void> _add(String text) async {
    final foods = text.split(RegExp(r'[,،;\n]|\s+and\s+')).map((t) => t.trim()).where((t) => t.isNotEmpty);
    final next = [..._have];
    for (final food in foods) {
      if (!next.any((h) => h.name.toLowerCase() == food.toLowerCase())) next.add(HomeFood(food));
    }
    _input.clear();
    if (next.length != _have.length) await _save(next);
  }

  /// When it goes off, or that it's gone.
  Future<void> _edit(HomeFood food) async {
    final today = dateOnly(DateTime.now());
    final picked = await openSheet<(String, DateTime?)>(context, (sheet) {
      ChoiceChip chip(String label, int days) {
        final day = DateTime(today.year, today.month, today.day + days);
        return ChoiceChip(label: Text(label), selected: food.goesOff == day, onSelected: (_) => Navigator.pop(sheet, ('date', day)));
      }

      return SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(food.name, style: Theme.of(sheet).textTheme.headlineSmall),
              const SizedBox(height: 4),
              Text('When does it go off?', style: Theme.of(sheet).textTheme.bodyMedium),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 6,
                children: [
                  chip('Today', 0),
                  chip('Tomorrow', 1),
                  chip('3 days', 3),
                  chip('1 week', 7),
                  chip('2 weeks', 14),
                  ActionChip(
                    avatar: const Icon(Icons.edit_calendar_outlined, size: 18),
                    label: Text(food.goesOff == null ? 'The day on the pack' : dayLabel(food.goesOff!)),
                    onPressed: () async {
                      final day = await showDatePicker(
                        context: sheet,
                        initialDate: food.goesOff ?? today,
                        firstDate: DateTime(today.year - 1, today.month, today.day),
                        lastDate: DateTime(today.year + 5),
                      );
                      if (day != null && sheet.mounted) Navigator.pop(sheet, ('date', dateOnly(day)));
                    },
                  ),
                ],
              ),
              const SizedBox(height: 10),
              if (food.goesOff != null) SheetOption(icon: Icons.event_busy_outlined, label: 'No date', onTap: () => Navigator.pop(sheet, ('date', null))),
              SheetOption(key: const ValueKey('food-gone'), icon: Icons.delete_outline, label: "It's gone", onTap: () => Navigator.pop(sheet, ('gone', null))),
            ],
          ),
        ),
      );
    });
    if (picked == null || !mounted) return;
    final (what, day) = picked;
    await _save([
      for (final item in _have)
        if (item.name != food.name) item else if (what == 'date') HomeFood(item.name, day),
    ]);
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
      final data = await AppScope.read(context).api.post('/api/recipes/cookable', {
        'have': [for (final food in _have) food.name],
        'soon': [for (final food in _have) if (food.soon(DateTime.now())) food.name],
      }) as Map;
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
    final suggestions = _common.where((c) => !_have.any((h) => h.name.toLowerCase() == c)).take(12).toList();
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
              children: [for (final food in _sorted) _chip(theme, food)],
            ),
          if (_have.isNotEmpty && _have.every((food) => food.goesOff == null))
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text('Tap a food to say when it goes off. Recipes that use it come first.', style: theme.textTheme.bodySmall),
            )
          else if (_have.any((food) => food.goesOff != null) && EveningReminder.instance.at == null)
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: TextButton.icon(
                key: const ValueKey('remind-food'),
                onPressed: () async {
                  await showEvening(context);
                  if (mounted) setState(() {});
                },
                icon: const Icon(Icons.notifications_none_rounded, size: 20),
                label: const Text('Remind me the evening before'),
              ),
            ),
          if (_loaded && (found == null || _have.length < 3)) ...[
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
              action: OutlinedButton(onPressed: _loaded ? _look : _start, child: const Text('Try again')),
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

  /// What goes off first stands first.
  List<HomeFood> get _sorted => [
        ...[..._have.where((f) => f.goesOff != null)]..sort((a, b) => a.goesOff!.compareTo(b.goesOff!)),
        ..._have.where((f) => f.goesOff == null),
      ];

  Widget _chip(ThemeData theme, HomeFood food) {
    final today = DateTime.now();
    final when = food.words(today);
    final soon = food.soon(today);
    final ink = soon ? theme.colorScheme.onPrimaryContainer : null;
    return ActionChip(
      key: ValueKey('food-${food.name}'),
      backgroundColor: soon ? theme.colorScheme.primaryContainer : null,
      avatar: Icon(when == null ? Icons.event_outlined : Icons.schedule_rounded, size: 18, color: ink),
      label: when == null
          ? Text(food.name)
          : Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [Text(food.name, style: TextStyle(color: ink)), Text(when, style: theme.textTheme.bodySmall?.copyWith(color: ink))],
            ),
      onPressed: () => _edit(food),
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
                      if (cookable.usesSoon.isNotEmpty)
                        Text(
                          'Uses up the ${cookable.usesSoon.take(3).join(', ')}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: theme.textTheme.bodySmall?.copyWith(color: scheme.primary, fontWeight: FontWeight.w700),
                        ),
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
