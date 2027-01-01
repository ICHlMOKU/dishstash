import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/eating.dart';
import '../util/evening.dart';
import '../util/format.dart';
import '../util/pantry.dart';
import '../widgets/common.dart';
import '../widgets/day_target.dart';
import '../widgets/evening_sheet.dart';
import '../widgets/plan_day_picker.dart';
import 'plan_week_screen.dart';
import 'recipe_picker.dart';
import 'recipe_screen.dart';

/// The week's meals, day by day, and turning the week into a grocery list.
class PlanTab extends StatefulWidget {
  const PlanTab({super.key});

  @override
  State<PlanTab> createState() => _PlanTabState();
}

class _PlanTabState extends State<PlanTab> {
  DateTime _week = startOfWeek(DateTime.now());
  List<PlanEntry>? _entries;
  DayTarget _target = const DayTarget();
  String? _error;
  int _loadedVersion = -1;

  static const _slots = ['Breakfast', 'Lunch', 'Dinner', 'Snack'];

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final version = AppScope.of(context).recipesVersion;
    if (version != _loadedVersion) {
      _loadedVersion = version;
      _load();
    }
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/plan', query: {'start': dayKey(_week), 'days': '7'});
      if (!mounted) return;
      setState(() {
        _entries = listOf((data as Map)['entries'], PlanEntry.fromJson);
        _target = DayTarget.fromJson(data['target']);
        _error = null;
      });
      unawaited(EveningReminder.instance.refresh(AppScope.read(context).api)); // the plan may have changed
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  void _moveWeek(int weeks) {
    setState(() {
      _week = _week.add(Duration(days: 7 * weeks));
      _entries = null;
    });
    _load();
  }

  Future<void> _add(DateTime day) async {
    final choice = await openSheet<String>(context, (sheet) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Text(dayLabel(day), style: Theme.of(sheet).textTheme.headlineSmall),
              ),
              SheetOption(icon: Icons.restaurant_menu, label: 'Pick a recipe', onTap: () => Navigator.pop(sheet, 'recipe')),
              SheetOption(icon: Icons.edit_note, label: 'Type a meal', detail: 'Like "Leftovers" or "Eating out"', onTap: () => Navigator.pop(sheet, 'note')),
              const SizedBox(height: 12),
            ],
          ),
        ));
    if (choice == null || !mounted) return;
    final state = AppScope.read(context);
    int? recipeId;
    String note = '';
    if (choice == 'recipe') {
      final picked = await RecipePicker.open(context, title: 'Pick a recipe');
      if (picked == null || picked.isEmpty) return;
      recipeId = picked.first.id;
    } else {
      final text = await askText(context, title: 'What are you having?', action: 'Next', hint: 'Leftovers');
      if (text == null) return;
      note = text;
    }
    if (!mounted) return;
    final slotPick = await openSheet<String>(context, (sheet) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Text('Which meal?', style: Theme.of(sheet).textTheme.headlineSmall),
              ),
              for (final slot in _slots)
                SheetOption(icon: _slotIcon(slot), label: slot, onTap: () => Navigator.pop(sheet, slot)),
              const SizedBox(height: 12),
            ],
          ),
        ));
    if (slotPick == null) return;
    try {
      await state.api.post('/api/plan', {'day': dayKey(day), 'slot': slotPick, 'recipe_id': recipeId, 'note': note});
      await _load();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _entryMenu(PlanEntry entry) async {
    final state = AppScope.read(context);
    final choice = await openSheet<String>(context, (sheet) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (entry.recipe != null)
                SheetOption(icon: Icons.open_in_full, label: 'Open recipe', onTap: () => Navigator.pop(sheet, 'open')),
              SheetOption(icon: Icons.event_repeat, label: 'Move to another day', onTap: () => Navigator.pop(sheet, 'move')),
              SheetOption(icon: Icons.delete_outline, label: 'Remove from plan', color: Palette.pomegranate, onTap: () => Navigator.pop(sheet, 'remove')),
              const SizedBox(height: 12),
            ],
          ),
        ));
    if (choice == null || !mounted) return;
    try {
      switch (choice) {
        case 'open':
          await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: entry.recipe!.id)));
        case 'move':
          final result = await openSheet<(DateTime, String)>(
            context,
            (_) => PlanDayPicker(
              title: 'Move to',
              initialDay: DateTime.tryParse(entry.day),
              initialSlot: entry.slot,
              action: 'Move',
            ),
          );
          if (result == null) return;
          final (day, slot) = result;
          await state.api.put('/api/plan/${entry.id}', {'day': dayKey(day), 'slot': slot});
          await _load();
        case 'remove':
          await state.api.delete('/api/plan/${entry.id}');
          await _load();
      }
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _weekToGroceries() async {
    final state = AppScope.read(context);
    try {
      final lists = listOf(await state.api.get('/api/lists'), GroceryListSummary.fromJson);
      if (lists.isEmpty || !mounted) return;
      var target = lists.first;
      if (lists.length > 1) {
        final picked = await openSheet<GroceryListSummary>(context, (sheet) => SafeArea(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                    child: Text('Add the week to which list?', style: Theme.of(sheet).textTheme.headlineSmall),
                  ),
                  for (final list in lists)
                    SheetOption(icon: Icons.shopping_basket_outlined, label: list.name, onTap: () => Navigator.pop(sheet, list)),
                  const SizedBox(height: 12),
                ],
              ),
            ));
        if (picked == null) return;
        target = picked;
      }
      final result = await state.api.post('/api/plan/to-list', {'start': dayKey(_week), 'days': 7, 'list_id': target.id}) as Map;
      if (mounted) showMessage(context, 'Added ${result['items']} items from ${result['recipes']} recipes to ${target.name}.${stayedOff(result['at_home'])}');
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _aim() async {
    final target = await editTarget(context, _target);
    if (target != null && mounted) setState(() => _target = target);
  }

  Future<void> _planWeek() async {
    final planned = await Navigator.of(context).push<int>(MaterialPageRoute(builder: (_) => PlanWeekScreen(week: _week)));
    if (planned == null || !mounted) return;
    await _load();
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(
        content: Text('$planned meal${planned == 1 ? '' : 's'} planned.'),
        behavior: SnackBarBehavior.floating,
        action: SnackBarAction(label: 'Put on groceries', onPressed: _weekToGroceries),
      ));
  }

  static IconData _slotIcon(String slot) {
    switch (slot) {
      case 'Breakfast':
        return Icons.free_breakfast_outlined;
      case 'Lunch':
        return Icons.lunch_dining_outlined;
      case 'Snack':
        return Icons.cookie_outlined;
      default:
        return Icons.dinner_dining_outlined;
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final entries = _entries;
    final today = dateOnly(DateTime.now());
    final thisWeek = _week == startOfWeek(today);
    return Scaffold(
      body: RefreshIndicator(
        onRefresh: _load,
        child: CustomScrollView(
          slivers: [
            SliverSafeArea(
              bottom: false,
              sliver: SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(20, 16, 12, 4),
                  child: Row(
                    children: [
                      const Expanded(child: PageTitle('Meal plan')),
                      ListenableBuilder(
                        listenable: EveningReminder.instance,
                        builder: (context, _) => IconButton(
                          key: const ValueKey('evening'),
                          tooltip: 'Remind me the evening before',
                          onPressed: () => showEvening(context),
                          icon: Icon(EveningReminder.instance.at == null ? Icons.notifications_none_rounded : Icons.notifications_active_rounded),
                        ),
                      ),
                      IconButton(
                        tooltip: 'Add this week to groceries',
                        onPressed: entries == null || entries.every((e) => e.recipe == null) ? null : _weekToGroceries,
                        icon: const Icon(Icons.add_shopping_cart),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 8),
                child: Row(
                  children: [
                    IconButton(tooltip: 'Previous week', onPressed: () => _moveWeek(-1), icon: const Icon(Icons.chevron_left)),
                    Expanded(
                      child: Column(
                        children: [
                          Text(thisWeek ? 'This week' : weekLabel(_week), style: theme.textTheme.titleMedium),
                          if (thisWeek) Text(weekLabel(_week), style: theme.textTheme.bodySmall),
                        ],
                      ),
                    ),
                    IconButton(tooltip: 'Next week', onPressed: () => _moveWeek(1), icon: const Icon(Icons.chevron_right)),
                  ],
                ),
              ),
            ),
            if (_error != null && entries == null)
              SliverFillRemaining(
                hasScrollBody: false,
                child: EmptyState(
                  icon: Icons.cloud_off_outlined,
                  title: "Can't load your plan",
                  message: _error!,
                  action: OutlinedButton(onPressed: _load, child: const Text('Try again')),
                ),
              )
            else if (entries == null)
              const SliverFillRemaining(hasScrollBody: false, child: Center(child: CircularProgressIndicator()))
            else
              SliverPadding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 40),
                sliver: SliverList.list(
                  children: [
                    Padding(
                      padding: const EdgeInsets.only(bottom: 14),
                      child: FilledButton.icon(
                        key: const ValueKey('plan-week'),
                        onPressed: _planWeek,
                        icon: const Icon(Icons.auto_awesome_rounded),
                        label: const Text('Plan my week'),
                      ),
                    ),
                    WeekSum(
                      days: [
                        for (var i = 0; i < 7; i++)
                          dayTotal(entries.where((e) => e.day == dayKey(DateTime(_week.year, _week.month, _week.day + i)))),
                      ],
                      target: _target,
                      onTarget: _aim,
                    ),
                    for (var i = 0; i < 7; i++) _day(theme, _week.add(Duration(days: i)), today, entries),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _day(ThemeData theme, DateTime day, DateTime today, List<PlanEntry> entries) {
    final key = dayKey(day);
    final dayEntries = entries.where((e) => e.day == key).toList()
      ..sort((a, b) => _slots.indexOf(a.slot).compareTo(_slots.indexOf(b.slot)));
    final isToday = day == today;
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.fromLTRB(16, 12, 8, 8),
      decoration: BoxDecoration(
        color: isToday ? theme.colorScheme.primaryContainer : theme.colorScheme.surfaceContainerLow,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  isToday ? 'Today, ${dayLabel(day)}' : dayLabel(day),
                  style: theme.textTheme.titleLarge?.copyWith(fontSize: 18),
                ),
              ),
              IconButton(tooltip: 'Add a meal', onPressed: () => _add(day), icon: const Icon(Icons.add_circle_outline)),
            ],
          ),
          if (dayEntries.isEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text('Nothing planned', style: theme.textTheme.bodySmall),
            ),
          for (final entry in dayEntries)
            InkWell(
              borderRadius: BorderRadius.circular(14),
              onTap: entry.recipe == null
                  ? () => _entryMenu(entry)
                  : () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: entry.recipe!.id))),
              onLongPress: () => _entryMenu(entry),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Row(
                  children: [
                    SizedBox(
                      width: 48,
                      height: 48,
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(12),
                        child: entry.recipe != null
                            ? NetImage(entry.recipe!.image)
                            : Container(color: theme.colorScheme.surface, child: Icon(_slotIcon(entry.slot), color: theme.colorScheme.outline)),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(entry.slot, style: theme.textTheme.bodySmall),
                          Text(
                            entry.recipe?.title ?? entry.note,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: theme.textTheme.titleMedium,
                          ),
                          if (entry.ahead.isNotEmpty)
                            Padding(
                              padding: const EdgeInsets.only(top: 3),
                              child: Text.rich(
                                TextSpan(children: [
                                  WidgetSpan(
                                    alignment: PlaceholderAlignment.middle,
                                    child: Padding(
                                      padding: const EdgeInsets.only(right: 5),
                                      child: Icon(Icons.nightlight_outlined, size: 14, color: theme.colorScheme.tertiary),
                                    ),
                                  ),
                                  TextSpan(text: 'The evening before: ${entry.ahead.join(' ')}'),
                                ]),
                                maxLines: 4,
                                overflow: TextOverflow.ellipsis,
                                style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.tertiary),
                              ),
                            ),
                        ],
                      ),
                    ),
                    IconButton(
                      tooltip: 'More',
                      icon: const Icon(Icons.more_horiz),
                      onPressed: () => _entryMenu(entry),
                    ),
                  ],
                ),
              ),
            ),
          DaySum(total: dayTotal(dayEntries), target: _target),
        ],
      ),
    );
  }
}
