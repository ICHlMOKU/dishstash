import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/diets.dart';
import '../util/format.dart';
import '../widgets/common.dart';
import 'recipe_screen.dart';

/// Plan my week: say what you want, look at the ideas from your own recipes, change what you don't like, then put
/// them on the plan. Comes back with how many meals were planned.
class PlanWeekScreen extends StatefulWidget {
  const PlanWeekScreen({super.key, required this.week});

  /// The Monday of the week to fill.
  final DateTime week;

  @override
  State<PlanWeekScreen> createState() => _PlanWeekScreenState();
}

class _PlanWeekScreenState extends State<PlanWeekScreen> {
  static const _allSlots = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];
  static const _times = {0: 'Any time', 20: '20 min', 30: '30 min', 45: '45 min', 60: '1 hour'};
  static const _kept = 'plan_week_ask';

  final _wish = TextEditingController();
  late final List<DateTime> _week = [for (var i = 0; i < 7; i++) DateTime(widget.week.year, widget.week.month, widget.week.day + i)];
  late final Set<String> _days = _openDays();
  Set<String> _slots = {'Dinner'};
  Set<String> _diets = {};
  int _minutes = 0;
  bool _allDiets = false;

  List<MealIdea>? _ideas;
  List<String> _notes = const [];
  bool _busy = false;

  /// The meal another idea is being fetched for.
  MealIdea? _changing;
  final Set<int> _turnedDown = {};

  /// From today on; every day of a week that is still to come, or already over.
  Set<String> _openDays() {
    final today = dayKey(DateTime.now());
    final all = _week.map(dayKey);
    final open = all.where((day) => day.compareTo(today) >= 0).toSet();
    return open.isEmpty ? all.toSet() : open;
  }

  @override
  void initState() {
    super.initState();
    _remembered();
  }

  @override
  void dispose() {
    _wish.dispose();
    super.dispose();
  }

  /// What was picked last time, except the days and the wish.
  Future<void> _remembered() async {
    try {
      final kept = jsonDecode((await SharedPreferences.getInstance()).getString(_kept) ?? '{}') as Map;
      if (!mounted || kept.isEmpty) return;
      setState(() {
        _slots = {for (final slot in _allSlots) if ((kept['slots'] as List).contains(slot)) slot};
        _diets = {for (final diet in dietNames.keys) if ((kept['diets'] as List).contains(diet)) diet};
        _minutes = _times.containsKey(kept['minutes']) ? kept['minutes'] as int : 0;
      });
    } catch (_) {
      // the usual choices then
    }
  }

  Map<String, dynamic> get _ask => {
        'days': _days.toList()..sort(),
        'slots': _slots.toList(),
        'diets': _diets.toList(),
        'max_minutes': _minutes,
        'wish': _wish.text.trim(),
      };

  Future<Map?> _fetch(Map<String, dynamic> ask) async {
    try {
      return await AppScope.read(context).api.post('/api/plan/ideas', ask) as Map;
    } catch (e) {
      if (!mounted) return null;
      if (e is ApiException && (e.status == 404 || e.status == 405)) {
        showMessage(context, 'Your Dishstash server needs an update for this.');
      } else {
        showError(context, e);
      }
      return null;
    }
  }

  /// [fresh] leaves out what was just shown, as long as there is something else.
  Future<void> _find({bool fresh = false}) async {
    FocusScope.of(context).unfocus();
    setState(() => _busy = true);
    final avoid = fresh ? {..._turnedDown, for (final idea in _ideas!) ?idea.recipe?.id} : <int>{};
    final answer = await _fetch({..._ask, 'avoid': avoid.toList()});
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (answer == null) return;
      _turnedDown.clear();
      _ideas = listOf(answer['ideas'], MealIdea.fromJson);
      _notes = [for (final note in answer['notes'] as List? ?? const []) '$note'];
    });
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_kept, jsonEncode({'slots': _slots.toList(), 'diets': _diets.toList(), 'minutes': _minutes}));
    } catch (_) {
      // only a convenience
    }
  }

  Future<void> _another(MealIdea idea) async {
    if (idea.recipe != null) _turnedDown.add(idea.recipe!.id);
    setState(() => _changing = idea);
    final answer = await _fetch({
      ..._ask,
      'days': [idea.day],
      'slots': [idea.slot],
      'others': [
        for (final other in _ideas!)
          if (other != idea && other.recipe != null) {'day': other.day, 'recipe_id': other.recipe!.id},
      ],
      'avoid': _turnedDown.toList(),
      'quick': true,
    });
    if (!mounted) return;
    final found = answer == null ? const <MealIdea>[] : listOf(answer['ideas'], MealIdea.fromJson);
    setState(() {
      _changing = null;
      if (found.isEmpty || found.first.recipe == null) return;
      final at = _ideas!.indexOf(idea);
      if (at >= 0) _ideas![at] = found.first;
    });
    if (answer != null && (found.isEmpty || found.first.recipe == null)) {
      _turnedDown.clear();
      showMessage(context, 'That was the last one that fits. Starting over with the first.');
    }
  }

  Future<void> _put() async {
    final meals = _ideas!.where((idea) => idea.recipe != null).toList();
    setState(() => _busy = true);
    try {
      await AppScope.read(context).api.post('/api/plan/many', {
        'meals': [for (final meal in meals) {'day': meal.day, 'slot': meal.slot, 'recipe_id': meal.recipe!.id}],
      });
      if (mounted) Navigator.of(context).pop(meals.length);
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final ideas = _ideas;
    return PopScope(
      // back from the ideas goes to the choices
      canPop: ideas == null,
      onPopInvokedWithResult: (left, _) {
        if (!left) setState(() => _ideas = null);
      },
      child: Scaffold(
        appBar: AppBar(
          title: Text(ideas == null ? 'Plan my week' : 'Ideas for your week'),
          actions: [
            if (ideas != null)
              TextButton.icon(
                onPressed: _busy ? null : () => _find(fresh: true),
                icon: const Icon(Icons.refresh_rounded),
                label: const Text('All new'),
              ),
            const SizedBox(width: 8),
          ],
        ),
        body: ideas == null ? _choices() : _shown(ideas),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 16),
            child: ideas == null
                ? FilledButton.icon(
                    onPressed: _busy || _days.isEmpty || _slots.isEmpty ? null : _find,
                    icon: const Icon(Icons.auto_awesome_rounded),
                    label: Text(_busy ? 'Looking through your recipes…' : 'Show me ideas'),
                  )
                : FilledButton(
                    onPressed: _busy || ideas.every((idea) => idea.recipe == null) ? null : _put,
                    child: Text(_busy ? 'One moment…' : 'Put on my plan'),
                  ),
          ),
        ),
      ),
    );
  }

  Widget _choices() {
    final theme = Theme.of(context);
    final diets = [
      for (final (i, diet) in dietNames.keys.indexed)
        if (_allDiets || i < 5 || _diets.contains(diet)) diet,
    ];
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 4, 20, 24),
      children: [
        Text('Picked from your own recipes. Meals you already planned stay.', style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
        _heading('Days'),
        Row(
          children: [
            for (final (i, day) in _week.indexed) ...[
              if (i > 0) const SizedBox(width: 6),
              Expanded(child: _dayButton(theme, day)),
            ],
          ],
        ),
        _heading('Meals'),
        _pills([for (final slot in _allSlots) _pill(slot, _slots.contains(slot), () => _flip(_slots, slot))]),
        _heading('At most'),
        _pills([for (final MapEntry(key: minutes, value: name) in _times.entries) _pill(name, _minutes == minutes, () => _minutes = minutes)]),
        _heading('Diet'),
        _pills([
          for (final diet in diets) _pill(dietNames[diet]!, _diets.contains(diet), () => _flip(_diets, diet)),
          if (!_allDiets) _pill('More', false, () => _allDiets = true),
        ]),
        _heading('Anything else?'),
        TextField(
          controller: _wish,
          maxLength: 400,
          minLines: 1,
          maxLines: 3,
          textCapitalization: TextCapitalization.sentences,
          decoration: fieldDecoration(context, hint: 'Something light on Monday, eating out Friday').copyWith(counterText: ''),
        ),
      ],
    );
  }

  void _flip(Set<String> picked, String one) => picked.remove(one) || picked.add(one);

  Widget _heading(String text) => Padding(
        padding: const EdgeInsets.only(top: 24, bottom: 10),
        child: Text(text, style: Theme.of(context).textTheme.titleMedium),
      );

  Widget _pills(List<Widget> pills) => Wrap(spacing: 8, runSpacing: 4, children: pills);

  Widget _pill(String label, bool on, VoidCallback change) {
    final scheme = Theme.of(context).colorScheme;
    return ChoiceChip(
      showCheckmark: false,
      label: Text(label, style: TextStyle(color: on ? scheme.surface : scheme.onSurface)),
      selected: on,
      onSelected: (_) => setState(change),
    );
  }

  Widget _dayButton(ThemeData theme, DateTime day) {
    final scheme = theme.colorScheme;
    final key = dayKey(day);
    final on = _days.contains(key);
    final color = on ? scheme.surface : scheme.onSurface;
    return Semantics(
      button: true,
      selected: on,
      child: Material(
        color: on ? scheme.onSurface : scheme.surfaceContainerLow,
        borderRadius: BorderRadius.circular(16),
        child: InkWell(
          key: ValueKey('day-$key'),
          borderRadius: BorderRadius.circular(16),
          onTap: () => setState(() => _flip(_days, key)),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 10),
            child: Column(
              children: [
                Text(shortDayLabel(day).split(' ').first, maxLines: 1, style: theme.textTheme.bodySmall?.copyWith(color: color.withValues(alpha: 0.75))),
                Text('${day.day}', style: TextStyle(fontFamily: titleFont, fontWeight: FontWeight.w800, fontSize: 19, color: color)),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _shown(List<MealIdea> ideas) {
    final theme = Theme.of(context);
    final muted = theme.colorScheme.onSurfaceVariant;
    final days = {for (final idea in ideas) idea.day};
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 4, 20, 24),
      children: [
        for (final note in _notes)
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Text(note, style: theme.textTheme.bodySmall),
          ),
        if (ideas.isEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 16),
            child: Text('Every meal you picked is already planned.', style: theme.textTheme.bodyLarge),
          ),
        for (final day in days) ...[
          Padding(
            padding: const EdgeInsets.only(top: 14, bottom: 4),
            child: Text(DateTime.tryParse(day) == null ? day : dayLabel(DateTime.parse(day)), style: theme.textTheme.titleMedium?.copyWith(color: muted)),
          ),
          for (final idea in ideas.where((idea) => idea.day == day)) _idea(theme, idea),
        ],
      ],
    );
  }

  Widget _idea(ThemeData theme, MealIdea idea) {
    final recipe = idea.recipe;
    final about = [if (_slots.length > 1) idea.slot, if (recipe != null) minutesText(recipe.totalMinutes)].where((part) => part.isNotEmpty).join(', ');
    final waiting = _changing == idea;
    return InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: recipe == null ? null : () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: recipe.id))),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Row(
          children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(16),
              child: SizedBox(width: 68, height: 68, child: NetImage(recipe?.image, icon: recipe == null ? Icons.event_available_outlined : Icons.restaurant_outlined)),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(recipe?.title ?? 'Left open', maxLines: 2, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleMedium),
                  if (about.isNotEmpty) Text(about, style: theme.textTheme.bodySmall),
                  if (idea.why.isNotEmpty) Text(idea.why, style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.tertiary)),
                ],
              ),
            ),
            IconButton(
              tooltip: 'Another idea',
              onPressed: _busy || _changing != null ? null : () => _another(idea),
              icon: waiting ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2.5)) : const Icon(Icons.refresh_rounded),
            ),
            IconButton(
              tooltip: 'Take this one out',
              onPressed: _busy || _changing != null ? null : () => setState(() => _ideas!.remove(idea)),
              icon: const Icon(Icons.close_rounded),
            ),
          ],
        ),
      ),
    );
  }
}
