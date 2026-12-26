import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/format.dart';
import '../widgets/common.dart';
import '../widgets/import_jobs.dart';
import 'add_sheet.dart';
import 'fridge_screen.dart';
import 'recipe_screen.dart';
import 'settings_screen.dart';

/// Every recipe you've saved: a search, what's at home, one Filter button, your latest save large, then all the others.
/// Kept this bare on purpose: everything that narrows the list down is behind Filter, or sorted in the Folders tab.
class RecipesTab extends StatefulWidget {
  const RecipesTab({super.key});

  @override
  State<RecipesTab> createState() => _RecipesTabState();
}

class _Filter {
  const _Filter(this.id, this.label, this.icon);

  final String id;
  final String label;
  final IconData? icon;
}

class _RecipesTabState extends State<RecipesTab> {
  final _search = TextEditingController();
  Timer? _debounce;
  List<RecipeSummary>? _recipes;
  String _sort = 'new';
  String _filter = 'all';

  /// Where it was saved from ("instagram"), or null for everywhere.
  String? _from;
  int _loadedVersion = -1;
  String? _error;

  static const _sorts = {'new': 'Newest', 'old': 'Oldest', 'az': 'A to Z', 'quick': 'Quickest', 'cooked': 'Most cooked'};

  /// How many recipes you need before the latest one is shown large.
  static const _largeFrom = 3;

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

  /// The filters that fit at least one recipe.
  List<_Filter> _filters(List<RecipeSummary> recipes) => [
        const _Filter('all', 'All recipes', Icons.apps_rounded),
        if (recipes.any((recipe) => recipe.favourite)) const _Filter('favourite', 'Favourites', Icons.favorite_rounded),
        if (recipes.any((recipe) => recipe.hasVideo)) const _Filter('video', 'With video', Icons.play_arrow_rounded),
        if (recipes.any(_isQuick)) const _Filter('quick', '30 minutes or less', Icons.bolt_rounded),
      ];

  /// The places they were saved from, when there is more than one.
  List<_Filter> _sources(List<RecipeSummary> recipes) {
    final kinds = {for (final recipe in recipes) recipe.sourceKind};
    return kinds.length < 2 ? const [] : [for (final kind in kinds) _Filter(kind, kind == 'manual' ? 'Yours' : sourceName(kind), sourceIcon(kind))];
  }

  bool _matches(RecipeSummary recipe) =>
      (_from == null || recipe.sourceKind == _from) &&
      switch (_filter) {
        'favourite' => recipe.favourite,
        'video' => recipe.hasVideo,
        'quick' => _isQuick(recipe),
        _ => true,
      };

  Future<void> _chooseFilter(List<RecipeSummary> all) {
    return openSheet<void>(
      context,
      (sheet) => StatefulBuilder(
        builder: (sheet, setSheet) {
          void pick(VoidCallback change) {
            setState(change);
            setSheet(() {});
          }

          final sources = _sources(all);
          return SafeArea(
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _Choices(
                    title: 'Show',
                    choices: _filters(all),
                    selected: _filter,
                    onSelect: (id) => pick(() => _filter = id),
                  ),
                  if (sources.isNotEmpty)
                    _Choices(
                      title: 'Saved from',
                      choices: [const _Filter('', 'Everywhere', Icons.public_rounded), ...sources],
                      selected: _from ?? '',
                      onSelect: (id) => pick(() => _from = id.isEmpty ? null : id),
                    ),
                  _Choices(
                    title: 'Sort by',
                    choices: [for (final entry in _sorts.entries) _Filter(entry.key, entry.value, null)],
                    selected: _sort,
                    onSelect: (id) {
                      pick(() => _sort = id);
                      _load();
                    },
                  ),
                  const SizedBox(height: 20),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton(onPressed: () => Navigator.pop(sheet), child: const Text('Done')),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  void _clearFilter() {
    final sorted = _sort != 'new';
    setState(() {
      _filter = 'all';
      _from = null;
      _sort = 'new';
    });
    if (sorted) _load();
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final theme = Theme.of(context);
    final all = _recipes;
    final searching = _search.text.trim().isNotEmpty;
    final shown = all?.where(_matches).toList();
    // what the Filter button says while something is picked
    final picked = [
      if (all != null && _filter != 'all') ..._filters(all).where((filter) => filter.id == _filter).map((filter) => filter.label),
      if (_from != null) _from == 'manual' ? 'Yours' : sourceName(_from!),
      if (_sort != 'new') _sorts[_sort]!,
    ];
    final latest = !searching && picked.isEmpty && all != null && all.length >= _largeFrom ? all.first : null;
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
                padding: const EdgeInsets.fromLTRB(20, 14, 14, 0),
                child: Row(
                  children: [
                    Expanded(child: Text("What's cooking?", style: theme.textTheme.headlineMedium)),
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
              child: _SearchBar(controller: _search, onChanged: _onSearch, onClear: _clearSearch),
            ),
          ),
          if (all != null && all.isNotEmpty)
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
                child: Row(
                  children: [
                    _Pill(
                      key: const ValueKey('what-can-i-cook'),
                      icon: Icons.kitchen_outlined,
                      label: "What's at home?",
                      onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const FridgeScreen())),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Align(
                        alignment: AlignmentDirectional.centerEnd,
                        child: _Pill(
                          key: const ValueKey('filter'),
                          icon: Icons.tune_rounded,
                          label: picked.isEmpty ? 'Filter' : picked.join(', '),
                          selected: picked.isNotEmpty,
                          onTap: () => _chooseFilter(all),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          const SliverToBoxAdapter(child: Padding(padding: EdgeInsets.only(top: 8), child: ImportJobsStrip())),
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
              child: picked.isNotEmpty && all.isNotEmpty
                  ? EmptyState(
                      icon: Icons.tune_rounded,
                      title: 'Nothing fits this filter',
                      message: picked.join(', '),
                      action: OutlinedButton(onPressed: _clearFilter, child: const Text('Show all recipes')),
                    )
                  : searching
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
            if (latest != null) SliverToBoxAdapter(child: _LatestCard(recipe: latest, onTap: () => _open(latest))),
            SliverToBoxAdapter(
              child: _SectionHeader(title: searching ? 'Found' : (picked.isEmpty ? 'All recipes' : picked.first), count: shown.length),
            ),
            RecipeGrid(recipes: latest == null ? shown : shown.skip(1).toList(), onTap: _open, bottomPadding: 32),
          ],
        ],
      ),
    );
  }
}

/// A small labelled button under the search.
class _Pill extends StatelessWidget {
  const _Pill({super.key, this.icon, required this.label, required this.onTap, this.selected = false});

  final IconData? icon;
  final String label;
  final VoidCallback onTap;
  final bool selected;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final ink = selected ? scheme.surface : scheme.onSurface;
    return Material(
      color: selected ? scheme.onSurface : scheme.surfaceContainerLow,
      shape: const StadiumBorder(),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: EdgeInsets.fromLTRB(icon == null ? 16 : 12, 10, 16, 10),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (icon != null) ...[Icon(icon, size: 18, color: ink), const SizedBox(width: 7)],
              Flexible(child: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleSmall?.copyWith(color: ink))),
            ],
          ),
        ),
      ),
    );
  }
}

/// One question in the Filter sheet, with its answers as pills.
class _Choices extends StatelessWidget {
  const _Choices({required this.title, required this.choices, required this.selected, required this.onSelect});

  final String title;
  final List<_Filter> choices;
  final String selected;
  final ValueChanged<String> onSelect;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: 14, bottom: 8),
          child: Text(title, style: Theme.of(context).textTheme.titleMedium),
        ),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (final choice in choices)
              _Pill(
                key: ValueKey('choice-${choice.id}'),
                icon: choice.icon,
                label: choice.label,
                selected: choice.id == selected,
                onTap: () => onSelect(choice.id),
              ),
          ],
        ),
      ],
    );
  }
}

/// The search pill.
class _SearchBar extends StatelessWidget {
  const _SearchBar({
    required this.controller,
    required this.onChanged,
    required this.onClear,
  });

  final TextEditingController controller;
  final ValueChanged<String> onChanged;
  final VoidCallback onClear;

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
        ],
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

/// Your latest save, large.
class _LatestCard extends StatelessWidget {
  const _LatestCard({required this.recipe, required this.onTap});

  final RecipeSummary recipe;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final minutes = minutesText(recipe.totalMinutes);
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
      child: AspectRatio(
        aspectRatio: 1.35,
        child: Material(
          key: const ValueKey('latest'),
          borderRadius: BorderRadius.circular(26),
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
                      stops: [0.4, 1],
                      colors: [Color(0x00000000), Color(0xE60B1512)],
                    ),
                  ),
                ),
                if (recipe.hasVideo) const Positioned(top: 14, right: 14, child: PlayMark(size: 34)),
                Positioned(
                  left: 20,
                  right: 20,
                  bottom: 18,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        minutes.isEmpty ? 'Just saved' : 'Just saved, $minutes',
                        style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: Palette.saffronBright),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        recipe.title,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontFamily: titleFont,
                          fontFamilyFallback: fallbackFonts,
                          fontSize: 24,
                          fontWeight: FontWeight.w800,
                          height: 1.15,
                          color: Colors.white,
                        ),
                      ),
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
