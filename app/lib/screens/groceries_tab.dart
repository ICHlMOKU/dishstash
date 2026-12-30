import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/foreground.dart';
import '../util/format.dart';
import '../util/kept.dart';
import '../widgets/common.dart';
import '../widgets/pantry_sheet.dart';
import '../widgets/people_sheet.dart';
import 'grocery_item_editor.dart';

/// The grocery list, sorted into shop aisles, shared live with whoever you invite.
class GroceriesTab extends StatefulWidget {
  const GroceriesTab({super.key, required this.requestedList});

  /// Set from outside (an invite link) to switch to a list.
  final ValueNotifier<int?> requestedList;

  @override
  State<GroceriesTab> createState() => _GroceriesTabState();
}

class _GroceriesTabState extends State<GroceriesTab> with WidgetsBindingObserver {
  final _input = TextEditingController();
  final _inputFocus = FocusNode();
  List<GroceryListSummary> _lists = [];
  GroceryListDetail? _list;
  int? _listId;
  String? _error;
  Timer? _sync;
  bool _showBasket = true;

  /// The dish the list is narrowed down to; null for everything.
  String? _dish;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    widget.requestedList.addListener(_onRequested);
    WidgetsBinding.instance.addPostFrameCallback((_) => _start());
    _sync = Timer.periodic(const Duration(seconds: 8), (_) {
      if (appInForeground) _refresh(quiet: true);
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    widget.requestedList.removeListener(_onRequested);
    _sync?.cancel();
    _input.dispose();
    _inputFocus.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _refresh(quiet: true);
  }

  void _onRequested() {
    final id = widget.requestedList.value;
    if (id == null) return;
    widget.requestedList.value = null;
    _select(id);
  }

  Future<void> _start() async {
    final prefs = await SharedPreferences.getInstance();
    _listId = prefs.getInt('grocery_list');
    await _loadLists();
  }

  Future<void> _loadLists() async {
    try {
      final data = await AppScope.read(context).api.get('/api/lists');
      if (!mounted) return;
      final lists = listOf(data, GroceryListSummary.fromJson);
      setState(() => _lists = lists);
      if (lists.isEmpty) return;
      final current = lists.any((l) => l.id == _listId) ? _listId! : lists.first.id;
      await _select(current);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  Future<void> _select(int id) async {
    if (id != _listId) _dish = null;
    _listId = id;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setInt('grocery_list', id);
    await _refresh();
  }

  Future<void> _refresh({bool quiet = false}) async {
    final id = _listId;
    if (id == null || !mounted) return;
    final state = AppScope.read(context);
    // ticks made without a connection go first, so the list that comes back has them
    if (state.kept.waiting.value > 0 && !state.kept.offline.value) {
      await state.sendTicks().timeout(const Duration(seconds: 3), onTimeout: () {}); // one that gets no answer doesn't keep the list waiting
    }
    if (!mounted) return;
    final ticked = _ticked;
    try {
      final data = await state.api.get('/api/lists/$id');
      if (!mounted || id != _listId) return;
      if (quiet && ticked != _ticked) return; // something was ticked meanwhile: this is older than what's on the screen
      final detail = GroceryListDetail.fromJson(Map<String, dynamic>.from(data as Map));
      if (quiet && _list != null && _list!.id == detail.id && _list!.version == detail.version) return;
      setState(() {
        _list = detail;
        _error = null;
      });
    } catch (e) {
      if (!mounted || quiet) return;
      if (e.toString().contains("isn't one of yours")) {
        await _loadLists();
      } else {
        setState(() => _error = e.toString());
      }
    }
  }

  Future<void> _addItem() async {
    final text = _input.text.trim();
    final id = _listId;
    if (text.isEmpty || id == null) return;
    _input.clear();
    _inputFocus.requestFocus();
    try {
      final data = await AppScope.read(context).api.post('/api/lists/$id/items', {'text': text});
      if (!mounted) return;
      setState(() => _list = GroceryListDetail.fromJson(Map<String, dynamic>.from(data as Map)));
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  int _ticked = 0;

  Future<void> _toggle(GroceryItem item) async {
    final state = AppScope.read(context);
    final list = _listId;
    if (list == null) return;
    _ticked++;
    setState(() => item.checked = !item.checked);
    final went = await state.tick(list, item);
    _ticked++;
    if (!mounted) return;
    if (went == TickSent.unknown) {
      setState(() => item.checked = !item.checked);
      await _refresh();
      if (!mounted) return;
      final still = _list?.items.any((i) => i.uid.isEmpty) ?? true;
      showMessage(
          context,
          state.kept.offline.value
              ? "This list is from before an update. Tick this when you're back online."
              : still
                  ? 'Update your Dishstash server to tick things off.'
                  : 'The list was brought up to date. Tick this again.');
      return;
    }
    if (went == TickSent.gone) showMessage(context, '${item.name} was changed or removed meanwhile.');
    if (went == TickSent.done || went == TickSent.gone) await _refresh(quiet: went == TickSent.done);
  }

  Future<void> _delete(GroceryItem item) async {
    final api = AppScope.read(context).api;
    setState(() => _list?.items.removeWhere((i) => i.id == item.id));
    try {
      await api.delete('/api/lists/$_listId/items/${item.id}?uid=${item.uid}');
    } catch (e) {
      if (mounted) showError(context, e);
      await _refresh();
    }
  }

  Future<void> _edit(GroceryItem item) async {
    final list = _list;
    if (list == null) return;
    final api = AppScope.read(context).api;
    final result = await editGroceryItem(context, item, list.categories);
    if (result == null) return;
    try {
      if (result['always'] == true) {
        final now = await api.get('/api/me/pantry') as Map;
        await api.put('/api/me/pantry', {'foods': [...now['foods'] as List, item.name]});
        await api.delete('/api/lists/${list.id}/items/${item.id}?uid=${item.uid}');
        await _refresh();
        if (mounted) showMessage(context, '${item.name} is always at home now, so recipes leave it off your list.');
        return;
      }
      await api.put('/api/lists/${list.id}/items/${item.id}', {...result, 'uid': item.uid});
      await _refresh();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _switchList() async {
    final picked = await openSheet<int>(context, (sheet) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Text('Your lists', style: Theme.of(sheet).textTheme.headlineSmall),
              ),
              for (final list in _lists)
                SheetOption(
                  icon: list.id == _listId ? Icons.check_circle : (list.shared || !list.isOwner ? Icons.group_outlined : Icons.shopping_basket_outlined),
                  label: list.name,
                  detail: [
                    '${list.openCount} to buy',
                    if (!list.isOwner) 'from ${list.ownerName}',
                  ].join('  ·  '),
                  onTap: () => Navigator.pop(sheet, list.id),
                ),
              SheetOption(icon: Icons.add, label: 'New list', onTap: () => Navigator.pop(sheet, -1)),
              const SizedBox(height: 12),
            ],
          ),
        ));
    if (picked == null || !mounted) return;
    if (picked != -1) {
      await _select(picked);
      return;
    }
    final name = await askText(context, title: 'New list', action: 'Create', hint: 'Weekend shop');
    if (name == null || !mounted) return;
    final api = AppScope.read(context).api;
    try {
      final created = await api.post('/api/lists', {'name': name}) as Map;
      _listId = (created['id'] as num).toInt();
      await _loadLists();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _menu(String value) async {
    final list = _list;
    if (list == null) return;
    final api = AppScope.read(context).api;
    final path = '/api/lists/${list.id}';
    try {
      switch (value) {
        case 'pantry':
          await showPantry(context);
        case 'invite':
          await shareInvite(context, path, list.name, 'grocery list');
        case 'people':
          final left = await showPeople(context, path: path, name: list.name, what: 'list', people: list.members, isOwner: list.isOwner);
          if (left) {
            _listId = null;
            _list = null;
          }
          await _loadLists();
        case 'clear_checked':
          await api.post('$path/clear', {'which': 'checked'});
          await _refresh();
        case 'clear_all':
          final empty = await confirm(context, title: 'Empty ${list.name}?', message: 'Every item comes off the list.', action: 'Empty list', danger: true);
          if (!empty) return;
          await api.post('$path/clear', {'which': 'all'});
          await _refresh();
        case 'rename':
          final name = await askText(context, title: 'Rename list', action: 'Save', initial: list.name);
          if (name == null) return;
          await api.put(path, {'name': name});
          await _loadLists();
        case 'delete':
          final sure = await confirm(context, title: 'Delete ${list.name}?', message: 'The list and its items are deleted for everyone.', action: 'Delete', danger: true);
          if (!sure) return;
          await api.delete(path);
          _listId = null;
          _list = null;
          await _loadLists();
      }
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final list = _list;
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 16, 8, 8),
              child: Row(
                children: [
                  Expanded(
                    child: InkWell(
                      borderRadius: BorderRadius.circular(12),
                      onTap: _lists.isEmpty ? null : _switchList,
                      child: Row(
                        children: [
                          Flexible(child: PageTitle(list?.name ?? 'Groceries')),
                          const SizedBox(width: 4),
                          const Icon(Icons.expand_more),
                        ],
                      ),
                    ),
                  ),
                  if (list != null && list.isOwner)
                    IconButton(
                      tooltip: 'Invite someone',
                      icon: const Icon(Icons.person_add_alt),
                      onPressed: () => _menu('invite'),
                    ),
                  if (list != null)
                    PopupMenuButton<String>(
                      onSelected: _menu,
                      itemBuilder: (_) => [
                        const PopupMenuItem(value: 'people', child: Text('Who can see this')),
                        const PopupMenuItem(value: 'pantry', child: Text('Always at home')),
                        const PopupMenuItem(value: 'clear_checked', child: Text('Remove ticked items')),
                        const PopupMenuItem(value: 'clear_all', child: Text('Empty the list')),
                        if (list.isOwner) const PopupMenuItem(value: 'rename', child: Text('Rename')),
                        if (list.isOwner) const PopupMenuItem(value: 'delete', child: Text('Delete list')),
                      ],
                    ),
                ],
              ),
            ),
            if (list != null && list.members.length > 1)
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Text(
                  'Shared with ${list.members.where((m) => m.id != AppScope.of(context).user?.id).map((m) => m.displayName).join(', ')}',
                  style: theme.textTheme.bodySmall,
                ),
              ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: TextField(
                controller: _input,
                focusNode: _inputFocus,
                textInputAction: TextInputAction.done,
                textCapitalization: TextCapitalization.sentences,
                onSubmitted: (_) => _addItem(),
                decoration: fieldDecoration(
                  context,
                  hint: 'Add an item, like 2 lemons',
                  prefix: const Icon(Icons.add),
                  suffix: IconButton(icon: const Icon(Icons.arrow_upward), tooltip: 'Add', onPressed: _addItem),
                ),
              ),
            ),
            ValueListenableBuilder(
              valueListenable: AppScope.of(context).kept.unkept,
              builder: (context, unkept, _) => !unkept
                  ? const SizedBox.shrink()
                  : const _Notice(
                      key: ValueKey('ticks-unkept'),
                      title: "Keep the app open until you're back online.",
                      text: "This phone couldn't save what you ticked, so it would be lost. It may be full."),
            ),
            ValueListenableBuilder(
              valueListenable: AppScope.of(context).kept.unsure,
              builder: (context, names, _) => names.isEmpty
                  ? const SizedBox.shrink()
                  : _Notice(
                      key: const ValueKey('ticks-unsure'),
                      title: 'Check these on the list: ${names.join(', ')}.',
                      text: "You ticked or unticked them before Dishstash was updated, and it isn't certain that it arrived.",
                      onRead: AppScope.read(context).kept.unsureRead),
            ),
            Expanded(child: _body(theme, list)),
          ],
        ),
      ),
    );
  }

  Widget _body(ThemeData theme, GroceryListDetail? list) {
    if (list == null) {
      if (_error != null) {
        return EmptyState(
          icon: Icons.cloud_off_outlined,
          title: "Can't load your list",
          message: _error!,
          action: OutlinedButton(onPressed: _loadLists, child: const Text('Try again')),
        );
      }
      return const Center(child: CircularProgressIndicator());
    }
    // only what one dish needs, when it was tapped; a dish that is off the list by now shows everything again
    final dish = list.dishes.indexWhere((d) => d.key == _dish);
    final shown = dish < 0 ? list.items : list.items.where((i) => i.dishes.contains(dish)).toList();
    final open = shown.where((i) => !i.checked).toList();
    final done = shown.where((i) => i.checked).toList();
    if (list.items.isEmpty) {
      return ListView(
        children: const [
          EmptyState(
            icon: Icons.shopping_basket_outlined,
            title: 'Nothing to buy yet',
            message: 'Type items above, or open a recipe and tap Groceries to add its ingredients.',
          ),
        ],
      );
    }
    final order = list.categories.isEmpty ? <String>[] : list.categories;
    final groups = <String, List<GroceryItem>>{};
    for (final item in open) {
      groups.putIfAbsent(item.category, () => []).add(item);
    }
    final categories = groups.keys.toList()
      ..sort((a, b) {
        final ia = order.indexOf(a);
        final ib = order.indexOf(b);
        return (ia < 0 ? 999 : ia).compareTo(ib < 0 ? 999 : ib);
      });
    return RefreshIndicator(
      onRefresh: _refresh,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(8, 0, 8, 40),
        children: [
          if (list.dishes.isNotEmpty) _Dishes(list: list, picked: dish, onPick: (key) => setState(() => _dish = key)),
          for (final category in categories) ...[
            _SectionLabel(category, count: groups[category]!.length),
            for (final item in groups[category]!) _row(theme, item, narrowed: dish >= 0),
          ],
          if (done.isNotEmpty) ...[
            InkWell(
              onTap: () => setState(() => _showBasket = !_showBasket),
              child: Row(
                children: [
                  Expanded(child: _SectionLabel('In the basket', count: done.length)),
                  Padding(
                    padding: const EdgeInsets.only(right: 12, top: 12),
                    child: Icon(_showBasket ? Icons.expand_less : Icons.expand_more, color: theme.colorScheme.onSurfaceVariant),
                  ),
                ],
              ),
            ),
            if (_showBasket) for (final item in done) _row(theme, item, narrowed: dish >= 0),
          ],
        ],
      ),
    );
  }

  Widget _row(ThemeData theme, GroceryItem item, {bool narrowed = false}) {
    final others = [for (final place in item.dishes) if (place < _list!.dishes.length && !(narrowed && _list!.dishes[place].key == _dish)) apart(_list!.dishes[place].title)];
    final what = item.dishes.isEmpty ? (item.recipeTitle.isEmpty ? '' : 'For ${apart(item.recipeTitle)}') : others.isEmpty ? '' : '${narrowed ? 'Also for' : 'For'} ${others.join(', ')}';
    return Dismissible(
      key: ValueKey('item-${item.id}'),
      direction: DismissDirection.endToStart,
      background: Container(
        alignment: Alignment.centerRight,
        padding: const EdgeInsets.only(right: 24),
        decoration: BoxDecoration(color: Palette.pomegranate, borderRadius: BorderRadius.circular(14)),
        child: const Icon(Icons.delete_outline, color: Colors.white),
      ),
      onDismissed: (_) => _delete(item),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: () => _toggle(item),
        onLongPress: () => _edit(item),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          child: Row(
            children: [
              Icon(
                item.checked ? Icons.check_circle : Icons.radio_button_unchecked,
                color: item.checked ? Palette.pistachio : theme.colorScheme.outline,
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text.rich(
                      TextSpan(children: [
                        TextSpan(text: apart(item.name), style: theme.textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w600)),
                        if (item.amount.isNotEmpty)
                          TextSpan(text: '   ${item.amount}', style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
                      ]),
                      style: TextStyle(
                        decoration: item.checked ? TextDecoration.lineThrough : null,
                        color: item.checked ? theme.colorScheme.onSurfaceVariant : null,
                      ),
                    ),
                    if (what.isNotEmpty)
                      Text(what, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodySmall),
                  ],
                ),
              ),
              IconButton(
                visualDensity: VisualDensity.compact,
                tooltip: 'Edit',
                icon: Icon(Icons.edit_outlined, size: 20, color: theme.colorScheme.onSurfaceVariant),
                onPressed: () => _edit(item),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The dishes the list is for, each with how much of it is still to buy. Tap one to see only what it needs.
class _Dishes extends StatelessWidget {
  const _Dishes({required this.list, required this.picked, required this.onPick});

  final GroceryListDetail list;

  /// The place of the dish that is picked, or -1.
  final int picked;
  final void Function(String? key) onPick;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 8),
          child: Text('Shopping for', style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
        ),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 10),
          child: Row(
            children: [
              for (final (i, dish) in list.dishes.indexed)
                Padding(
                  padding: const EdgeInsets.only(right: 10),
                  child: _DishCard(
                    dish: dish,
                    left: list.items.where((item) => !item.checked && item.dishes.contains(i)).length,
                    picked: i == picked,
                    onTap: () => onPick(i == picked ? null : dish.key),
                  ),
                ),
            ],
          ),
        ),
      ],
    );
  }
}

class _DishCard extends StatelessWidget {
  const _DishCard({required this.dish, required this.left, required this.picked, required this.onTap});

  final GroceryDish dish;
  final int left;
  final bool picked;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final ink = picked ? scheme.surface : scheme.onSurface;
    return Semantics(
      button: true,
      selected: picked,
      child: Material(
        key: ValueKey('dish-${dish.key}'),
        color: picked ? scheme.onSurface : scheme.surfaceContainerLow,
        borderRadius: BorderRadius.circular(18),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(8, 8, 16, 8),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                ClipRRect(borderRadius: BorderRadius.circular(12), child: SizedBox(width: 48, height: 48, child: NetImage(dish.image))),
                const SizedBox(width: 12),
                ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 170),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(dish.title, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleSmall?.copyWith(fontSize: 15, color: ink)),
                      const SizedBox(height: 2),
                      Text(left == 0 ? 'All in the basket' : '$left to buy', style: theme.textTheme.bodySmall?.copyWith(color: picked ? ink : null)),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _SectionLabel extends StatelessWidget {
  const _SectionLabel(this.text, {required this.count});

  final String text;
  final int count;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 18, 12, 4),
      child: Text('$text  ·  $count', style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
    );
  }
}

/// Something about ticks the person has to know.
class _Notice extends StatelessWidget {
  const _Notice({super.key, required this.title, required this.text, this.onRead});

  final String title;
  final String text;

  /// Null: it goes by itself.
  final VoidCallback? onRead;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      margin: const EdgeInsets.fromLTRB(16, 0, 16, 10),
      padding: EdgeInsets.fromLTRB(16, 12, 8, onRead == null ? 12 : 4),
      decoration: BoxDecoration(color: theme.colorScheme.surfaceContainerHigh, borderRadius: BorderRadius.circular(16)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: theme.textTheme.bodyMedium?.copyWith(fontWeight: FontWeight.w700)),
          Text(text, style: theme.textTheme.bodySmall),
          if (onRead != null) Align(alignment: Alignment.centerRight, child: TextButton(onPressed: onRead, child: const Text('OK'))),
        ],
      ),
    );
  }
}
