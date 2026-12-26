import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/categories.dart';
import '../util/diets.dart';
import '../util/format.dart';
import '../widgets/category_sheet.dart';
import '../widgets/common.dart';
import '../widgets/import_jobs.dart';
import 'add_sheet.dart';
import 'fridge_screen.dart';
import 'recipe_screen.dart';
import 'settings_screen.dart';

/// Every recipe you've saved: search, quick filters, your newest saves as a row of tall cards, then all of them.
class RecipesTab extends StatefulWidget {
  const RecipesTab({super.key});

  @override
  State<RecipesTab> createState() => _RecipesTabState();
}

class _Filter {
  const _Filter(this.id, this.label, this.icon);

  final String id;
  final String label;
  final IconData icon;
}

class _RecipesTabState extends State<RecipesTab> {
  final _search = TextEditingController();
  Timer? _debounce;
  List<RecipeSummary>? _recipes;
  String _sort = 'new';
  String _filter = 'all';

  /// The kind of dish shown, or null for all of them.
  String? _category;

  /// The diet shown, or null for all. Together with [_category]: keto sauces.
  String? _diet;
  int _loadedVersion = -1;
  String? _error;

  static const _sorts = {'new': 'Newest', 'old': 'Oldest', 'az': 'A to Z', 'quick': 'Quickest', 'cooked': 'Most cooked'};

  /// How many recipes you need before the newest ones get their own row at the top.
  static const _newestRowFrom = 6;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final version = AppScope.of(context).recipesVersion;
    if (version != _loadedVersion) {
      _loadedVersion = version;
      _load();
    }
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final api = AppScope.read(context).api;
    try {
      final data = await api.get('/api/recipes', query: {'q': _search.text.trim(), 'sort': _sort});
      if (!mounted) return;
      setState(() {
        _recipes = listOf(data, RecipeSummary.fromJson);
        _error = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString());
    }
  }

  void _onSearch(String _) {
    setState(() {});
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 300), _load);
  }

  void _clearSearch() {
    _search.clear();
    setState(() {});
    _load();
  }

  Future<void> _open(RecipeSummary recipe) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: recipe.id)));
  }

  static bool _isQuick(RecipeSummary recipe) {
    final minutes = recipe.totalMinutes;
    return minutes != null && minutes > 0 && minutes <= 30;
  }

  /// The quick filters that fit at least one recipe: all, videos, quick ones, and each place they came from.
  List<_Filter> _filters(List<RecipeSummary> recipes) {
    final filters = <_Filter>[const _Filter('all', 'All', Icons.apps_rounded)];
    if (recipes.any((recipe) => recipe.favourite)) {
      filters.add(const _Filter('favourite', 'Favourites', Icons.favorite_rounded));
    }
    if (recipes.any((recipe) => recipe.hasVideo)) {
      filters.add(const _Filter('video', 'Videos', Icons.play_arrow_rounded));
    }
    if (recipes.any(_isQuick)) {
      filters.add(const _Filter('quick', 'Quick', Icons.bolt_rounded));
    }
    final kinds = <String>[];
    for (final recipe in recipes) {
      if (!kinds.contains(recipe.sourceKind)) kinds.add(recipe.sourceKind);
    }
    if (kinds.length > 1) {
      for (final kind in kinds) {
        filters.add(_Filter('from:$kind', kind == 'manual' ? 'Yours' : sourceName(kind), sourceIcon(kind)));
      }
    }
    return filters;
  }

  bool _matches(RecipeSummary recipe) {
    switch (_filter) {
      case 'all':
        return true;
      case 'favourite':
        return recipe.favourite;
      case 'video':
        return recipe.hasVideo;
      case 'quick':
        return _isQuick(recipe);
      default:
        return _filter == 'from:${recipe.sourceKind}';
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final theme = Theme.of(context);
    final all = _recipes;
    final searching = _search.text.trim().isNotEmpty;
    // still loading, or a search without any: the choice waits
    final category = all != null && categoriesOf(all).any((c) => c.$1 == _category) ? _category : null;
    final inCategory = category == null ? all : all?.where((recipe) => recipe.category == category).toList();
    final diets = inCategory == null ? const <(String, int)>[] : dietsOf(inCategory);
    final diet = diets.any((d) => d.$1 == _diet) ? _diet : null;
    // each row counts what the other one leaves: with Keto on, Sauces says how many keto sauces there are
    final categories = all == null
        ? const <(String, int)>[]
        : categoriesOf(diet == null ? all : all.where((recipe) => recipe.diets.contains(diet)).toList());
    final picked = diet == null ? inCategory : inCategory?.where((recipe) => recipe.diets.contains(diet)).toList();
    final filters = picked == null ? const <_Filter>[] : _filters(picked);
    if (!filters.any((filter) => filter.id == _filter)) _filter = 'all';
    final shown = picked?.where(_matches).toList();
    final everything = category == null && diet == null;
    final newest = !searching && everything && _filter == 'all' && _sort == 'new' && all != null && all.length >= _newestRowFrom
        ? all.take(8).toList()
        : const <RecipeSummary>[];
    return RefreshIndicator(
      onRefresh: () async {
        await Future.wait([_load(), state.loadJobs()]);
      },
      child: CustomScrollView(
        slivers: [
          SliverSafeArea(
            bottom: false,
            sliver: SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 18, 14, 0),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(child: Text('What are we\ncooking today?', style: theme.textTheme.headlineMedium)),
                    const SizedBox(width: 12),
                    IconButton(
                      tooltip: 'Settings',
                      onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const SettingsScreen())),
                      icon: Avatar(state.user?.displayName ?? '', size: 40),
                    ),
                  ],
                ),
              ),
            ),
          ),
          SliverToBoxAdapter(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
              child: _SearchBar(
                controller: _search,
                onChanged: _onSearch,
                onClear: _clearSearch,
                sort: _sort,
                sorts: _sorts,
                onSort: (value) {
                  setState(() => _sort = value);
                  _load();
                },
              ),
            ),
          ),
          if (categories.length > 1 || category != null)
            SliverToBoxAdapter(
              child: _PillRow(
                key: const ValueKey('categories'),
                pills: [for (final (id, count) in categories) (id, categoryNames[id]!, categoryPicture(id), count)],
                selected: category,
                onSelect: (id) => setState(() => _category = id == category ? null : id),
              ),
            ),
          if (diets.isNotEmpty)
            SliverToBoxAdapter(
              child: _PillRow(
                key: const ValueKey('diets'),
                pills: [for (final (id, count) in diets) (id, dietNames[id]!, dietPicture(id), count)],
                selected: diet,
                onSelect: (id) => setState(() => _diet = id == diet ? null : id),
              ),
            ),
          if (filters.length > 1)
            SliverToBoxAdapter(
              child: _FilterRow(
                filters: filters,
                selected: _filter,
                onSelect: (id) => setState(() => _filter = id),
              ),
            ),
          const SliverToBoxAdapter(child: Padding(padding: EdgeInsets.only(top: 8), child: ImportJobsStrip())),
          if (!searching && everything && all != null && all.isNotEmpty)
            SliverToBoxAdapter(
              child: _FridgeTile(
                onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const FridgeScreen())),
              ),
            ),
          if (_error != null && all == null)
            SliverFillRemaining(
              hasScrollBody: false,
              child: EmptyState(
                icon: Icons.cloud_off_outlined,
                title: "Can't load your recipes",
                message: _error!,
                action: OutlinedButton(onPressed: _load, child: const Text('Try again')),
              ),
            )
          else if (all == null || shown == null)
            const SliverFillRemaining(hasScrollBody: false, child: Center(child: CircularProgressIndicator()))
          else if (shown.isEmpty)
            SliverFillRemaining(
              hasScrollBody: false,
              child: searching
                  ? EmptyState(icon: Icons.search_off, title: 'Nothing found', message: 'No recipe matches "${_search.text.trim()}".')
                  : EmptyState(
                      icon: Icons.ios_share,
                      title: 'Save your first recipe',
                      message: 'In Instagram, TikTok or your browser, tap Share and pick Dishstash. Or tap + to paste a link, scan a page or write one.',
                      action: FilledButton.icon(
                        onPressed: () => showAddSheet(context),
                        icon: const Icon(Icons.add),
                        label: const Text('Add recipe'),
                      ),
                    ),
            )
          else ...[
            if (newest.isNotEmpty) ...[
              const SliverToBoxAdapter(child: _SectionHeader(title: 'Just saved')),
              SliverToBoxAdapter(child: _NewestRow(recipes: newest, onTap: _open)),
            ],
            SliverToBoxAdapter(
              child: _SectionHeader(
                title: !everything
                    ? [if (diet != null) dietNames[diet]!, if (category != null) categoryNames[category]!].join(' · ')
                    : searching ? 'Found' : (newest.isNotEmpty ? 'All recipes' : 'Your recipes'),
                count: shown.length,
              ),
            ),
            RecipeGrid(recipes: shown, onTap: _open, bottomPadding: 32),
          ],
        ],
      ),
    );
  }
}

/// Opens "What can I cook?".
class _FridgeTile extends StatelessWidget {
  const _FridgeTile({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
      child: Material(
        key: const ValueKey('what-can-i-cook'),
        color: scheme.primaryContainer,
        borderRadius: BorderRadius.circular(18),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
            child: Row(
              children: [
                Icon(Icons.kitchen_outlined, color: scheme.onPrimaryContainer),
                const SizedBox(width: 12),
                Expanded(
                  child: Text("What can I cook with what's at home?", style: theme.textTheme.titleSmall?.copyWith(color: scheme.onPrimaryContainer)),
                ),
                Icon(Icons.chevron_right_rounded, color: scheme.onPrimaryContainer),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The white search pill, with the sort menu inside it on the right.
class _SearchBar extends StatelessWidget {
  const _SearchBar({
    required this.controller,
    required this.onChanged,
    required this.onClear,
    required this.sort,
    required this.sorts,
    required this.onSort,
  });

  final TextEditingController controller;
  final ValueChanged<String> onChanged;
  final VoidCallback onClear;
  final String sort;
  final Map<String, String> sorts;
  final ValueChanged<String> onSort;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return Container(
      height: 54,
      padding: const EdgeInsets.only(left: 16, right: 6),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(27),
        boxShadow: softShadow(context),
      ),
      child: Row(
        children: [
          Icon(Icons.search_rounded, color: scheme.onSurfaceVariant),
          const SizedBox(width: 10),
          Expanded(
            child: TextField(
              controller: controller,
              onChanged: onChanged,
              textInputAction: TextInputAction.search,
              style: theme.textTheme.bodyLarge,
              decoration: InputDecoration(
                hintText: 'Search recipes or ingredients',
                hintStyle: theme.textTheme.bodyLarge?.copyWith(color: scheme.onSurfaceVariant),
                isCollapsed: true,
                filled: false,
                border: InputBorder.none,
                enabledBorder: InputBorder.none,
                focusedBorder: InputBorder.none,
              ),
            ),
          ),
          if (controller.text.isNotEmpty)
            IconButton(tooltip: 'Clear the search', onPressed: onClear, icon: const Icon(Icons.close_rounded)),
          PopupMenuButton<String>(
            tooltip: 'Sort',
            initialValue: sort,
            onSelected: onSort,
            itemBuilder: (context) => [
              for (final entry in sorts.entries) PopupMenuItem(value: entry.key, child: Text(entry.value)),
            ],
            child: Container(
              width: 42,
              height: 42,
              decoration: BoxDecoration(color: scheme.surfaceContainerLow, shape: BoxShape.circle),
              child: Icon(Icons.swap_vert_rounded, color: scheme.onSurface),
            ),
          ),
        ],
      ),
    );
  }
}

/// The kinds of dishes you have, or the diets they fit, scrolling sideways. Tap one to see only those, again for all.
class _PillRow extends StatelessWidget {
  const _PillRow({super.key, required this.pills, required this.selected, required this.onSelect});

  /// Id, name, picture and how many recipes.
  final List<(String, String, String, int)> pills;
  final String? selected;
  final ValueChanged<String> onSelect;

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 0),
      child: Row(
        children: [
          for (final (id, name, picture, count) in pills)
            Padding(
              padding: const EdgeInsets.only(right: 8),
              child: PicturePill(
                key: ValueKey('pill-$id'),
                picture: picture,
                label: name,
                count: count,
                selected: id == selected,
                onTap: () => onSelect(id),
              ),
            ),
        ],
      ),
    );
  }
}

/// Round filter buttons with their names underneath, scrolling sideways.
class _FilterRow extends StatelessWidget {
  const _FilterRow({required this.filters, required this.selected, required this.onSelect});

  final List<_Filter> filters;
  final String selected;
  final ValueChanged<String> onSelect;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return SizedBox(
      height: 96,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 0),
        itemCount: filters.length,
        separatorBuilder: (context, index) => const SizedBox(width: 4),
        itemBuilder: (context, index) {
          final filter = filters[index];
          final on = filter.id == selected;
          return Semantics(
            button: true,
            selected: on,
            label: filter.label,
            excludeSemantics: true,
            child: GestureDetector(
              onTap: () => onSelect(filter.id),
              behavior: HitTestBehavior.opaque,
              child: SizedBox(
                width: 76,
                child: Column(
                  children: [
                    AnimatedContainer(
                      duration: const Duration(milliseconds: 180),
                      width: 56,
                      height: 56,
                      decoration: BoxDecoration(
                        color: on ? scheme.onSurface : scheme.surfaceContainerLowest,
                        borderRadius: BorderRadius.circular(20),
                        boxShadow: on ? null : softShadow(context, strength: 0.7),
                      ),
                      child: Icon(filter.icon, color: on ? scheme.surface : scheme.onSurface),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      filter.label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: theme.textTheme.bodySmall?.copyWith(
                        fontSize: 12,
                        fontWeight: on ? FontWeight.w800 : FontWeight.w600,
                        color: on ? scheme.onSurface : scheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

class _SectionHeader extends StatelessWidget {
  const _SectionHeader({required this.title, this.count});

  final String title;
  final int? count;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 18, 20, 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Expanded(child: Text(title, style: theme.textTheme.titleLarge)),
          if (count != null) Text('$count', style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w700)),
        ],
      ),
    );
  }
}

/// Your newest saves as tall cards, like the reels they came from.
class _NewestRow extends StatelessWidget {
  const _NewestRow({required this.recipes, required this.onTap});

  final List<RecipeSummary> recipes;
  final void Function(RecipeSummary) onTap;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 232,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 16),
        itemCount: recipes.length,
        separatorBuilder: (context, index) => const SizedBox(width: 12),
        itemBuilder: (context, index) => _TallCard(recipe: recipes[index], onTap: () => onTap(recipes[index])),
      ),
    );
  }
}

class _TallCard extends StatelessWidget {
  const _TallCard({required this.recipe, required this.onTap});

  final RecipeSummary recipe;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final minutes = minutesText(recipe.totalMinutes);
    return SizedBox(
      width: 140,
      child: Material(
        borderRadius: BorderRadius.circular(22),
        clipBehavior: Clip.antiAlias,
        color: Theme.of(context).colorScheme.surfaceContainerLow,
        child: InkWell(
          onTap: onTap,
          child: Stack(
            fit: StackFit.expand,
            children: [
              NetImage(recipe.image),
              const DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    stops: [0.45, 1],
                    colors: [Color(0x00000000), Color(0xCC0B1512)],
                  ),
                ),
              ),
              Positioned(top: 8, left: 8, child: SourceBadge(kind: recipe.sourceKind, video: recipe.hasVideo)),
              Positioned(
                left: 12,
                right: 12,
                bottom: 12,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      recipe.title,
                      maxLines: 3,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, height: 1.2, color: Colors.white),
                    ),
                    if (minutes.isNotEmpty) ...[
                      const SizedBox(height: 4),
                      Text(minutes, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Color(0xD9FFFFFF))),
                    ],
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
