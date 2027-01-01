import 'dart:async';
import 'dart:ui' show ImageFilter;

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/categories.dart';
import '../util/format.dart';
import '../widgets/category_sheet.dart';
import '../widgets/common.dart';
import '../widgets/import_jobs.dart';
import '../widgets/server_update_note.dart';
import '../widgets/update_card.dart';
import '../widgets/quick_scroll.dart';
import 'add_sheet.dart';
import 'fridge_screen.dart';
import 'recipe_screen.dart';
import 'settings_screen.dart';

/// Your latest recipe across the top of the screen, a search, the few you saved before it, and a button to all of them.
/// With [everything] it's the page behind that button: all recipes, however many, with ways to jump through them.
/// Kept this bare on purpose: everything that narrows the list down is behind the filter button, or sorted in the
/// Folders tab.
class RecipesTab extends StatefulWidget {
  const RecipesTab({super.key, this.everything = false});

  final bool everything;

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
  late String _sort = _usual;
  String _filter = 'all';

  /// The kind of dish picked on the page with everything ("rice"), or null for all.
  String? _dish;

  /// Where it was saved from ("instagram"), or null for everywhere.
  String? _from;
  int _loadedVersion = -1;

  /// The order without picking one: by name where you look something up, so a letter is easy to jump to.
  String get _usual => widget.everything ? 'az' : 'new';

  /// How many recipes are listed under the latest one.
  static const _few = 6;
  String? _error;

  static const _sorts = {'new': 'Newest', 'old': 'Oldest', 'az': 'A to Z', 'quick': 'Quickest', 'cooked': 'Most cooked', 'stars': 'Most stars'};

  /// Scrolled so far that recipes would run under the clock and battery, which then get a plain background.
  bool _past = false;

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
      (_dish == null || recipe.category == _dish) &&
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
    final sorted = _sort != _usual;
    setState(() {
      _filter = 'all';
      _from = null;
      _dish = null;
      _sort = _usual;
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
      if (_sort != _usual) _sorts[_sort]!,
    ];
    // the latest one with a photo, when there are others to list under it
    final latest = widget.everything || searching || picked.isNotEmpty || all == null || all.length < 2
        ? null
        : all.where((recipe) => recipe.image?.isNotEmpty ?? false).firstOrNull;
    final inset = MediaQuery.paddingOf(context).top;
    final topHeight = (MediaQuery.sizeOf(context).height * 0.47).clamp(300.0, 500.0);
    final settings = _SettingsButton(name: state.user?.displayName ?? '');
    final listed = [
      for (final recipe in shown ?? const <RecipeSummary>[])
        if (recipe != latest) recipe,
    ];
    // the first page only has the newest few: nobody finds one of a thousand by scrolling
    final short = !widget.everything && !searching && picked.isEmpty && listed.length > _few;
    final dishes = widget.everything && all != null ? categoriesOf(all) : const <(String, int)>[];
    Widget scroll([ScrollController? controller]) => CustomScrollView(
      controller: controller,
      slivers: [
          if (latest != null)
            SliverToBoxAdapter(
              key: const ValueKey('top-photo'),
              child: _LatestPhoto(recipe: latest, first: latest == all!.first, height: topHeight, corner: settings, onTap: () => _open(latest)),
            )
          else
            SliverSafeArea(
              key: const ValueKey('top-title'),
              bottom: false,
              sliver: SliverToBoxAdapter(
                child: Padding(
                  padding: EdgeInsets.fromLTRB(widget.everything ? 8 : 20, 12, 14, 12),
                  child: Row(
                    children: [
                      if (widget.everything) const Padding(padding: EdgeInsets.only(right: 8), child: BackButton()),
                      Expanded(child: PageTitle(widget.everything ? 'All recipes' : 'Recipes')),
                      if (!widget.everything) ...[const SizedBox(width: 12), settings],
                    ],
                  ),
                ),
              ),
            ),
          // keyed, so it keeps the keyboard when the photo above it makes room for what you search
          SliverToBoxAdapter(
            key: const ValueKey('search'),
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 4),
              child: Row(
                children: [
                  Expanded(child: _SearchBar(controller: _search, onChanged: _onSearch, onClear: _clearSearch)),
                  if (all != null && all.isNotEmpty) ...[
                    const SizedBox(width: 10),
                    _FilterButton(on: picked.isNotEmpty, onTap: () => _chooseFilter(all)),
                  ],
                ],
              ),
            ),
          ),
          if (dishes.length > 1)
            SliverToBoxAdapter(
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.fromLTRB(20, 12, 12, 0),
                child: Row(
                  children: [
                    for (final (id, count) in dishes)
                      Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: PicturePill(
                          key: ValueKey('dish-$id'),
                          picture: categoryPicture(id),
                          label: categoryNames[id]!,
                          count: count,
                          selected: id == _dish,
                          onTap: () => setState(() => _dish = id == _dish ? null : id),
                        ),
                      ),
                  ],
                ),
              ),
            ),
          if (!widget.everything)
            SliverToBoxAdapter(
              child: Padding(padding: const EdgeInsets.only(top: 12), child: Column(children: [UpdateCard(), const ServerUpdateNote(), const ImportJobsStrip()])),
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
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 16),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        picked.isNotEmpty
                            ? picked.join(', ')
                            : widget.everything
                            ? _recipesCount(listed.length)
                            : (searching ? 'Found' : (short ? 'Saved lately' : 'Your recipes')),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.titleLarge,
                      ),
                    ),
                    const SizedBox(width: 12),
                    if (picked.isNotEmpty)
                      _Pill(key: const ValueKey('show-all'), icon: Icons.close_rounded, label: 'Show all', onTap: _clearFilter)
                    else if (widget.everything)
                      _Pill(icon: Icons.swap_vert_rounded, label: _sorts[_sort]!, onTap: () => _chooseFilter(all))
                    else if (!searching)
                      _Pill(
                        key: const ValueKey('what-can-i-cook'),
                        icon: Icons.kitchen_outlined,
                        label: "What's at home?",
                        onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const FridgeScreen())),
                      ),
                  ],
                ),
              ),
            ),
            _RecipeList(recipes: short ? listed.sublist(0, _few) : listed, onTap: _open, small: widget.everything),
            if (short)
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 32),
                  child: OutlinedButton(
                    key: const ValueKey('see-all'),
                    onPressed: () => Navigator.of(context).push(
                      MaterialPageRoute<void>(builder: (_) => const Scaffold(body: RecipesTab(everything: true))),
                    ),
                    child: Text('See all ${_recipesCount(all.length)}'),
                  ),
                ),
              ),
          ],
        ],
    );
    return NotificationListener<ScrollUpdateNotification>(
      onNotification: (moved) {
        final past = moved.metrics.axis == Axis.vertical && moved.metrics.pixels > (latest == null ? 1 : topHeight - inset - 28);
        if (moved.depth == 0 && past != _past) setState(() => _past = past);
        return false;
      },
      child: Stack(
        children: [
          RefreshIndicator(
            onRefresh: () async {
              await Future.wait([_load(), state.loadJobs()]);
            },
            child: widget.everything
                ? QuickScroll(
                    // the letter you're at, when they're in that order
                    label: _sort != 'az' || listed.isEmpty
                        ? null
                        : (part) => listed[(part * (listed.length - 1)).round()].title.trim().characters.take(1).toString().toUpperCase(),
                    builder: scroll,
                  )
                : scroll(),
          ),
          Positioned(
            top: 0,
            left: 0,
            right: 0,
            height: inset,
            child: IgnorePointer(
              child: AnimatedOpacity(
                opacity: _past ? 1 : 0,
                duration: const Duration(milliseconds: 160),
                child: ColoredBox(color: theme.colorScheme.surface),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// "1 recipe", "1,250 recipes".
String _recipesCount(int count) =>
    '${count.toString().replaceAllMapped(RegExp(r'(\d)(?=(\d{3})+$)'), (match) => '${match[1]},')} recipe${count == 1 ? '' : 's'}';

/// Your picture in the corner, which opens the settings.
class _SettingsButton extends StatelessWidget {
  const _SettingsButton({required this.name});

  final String name;

  @override
  Widget build(BuildContext context) => IconButton(
        tooltip: 'Settings',
        onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const SettingsScreen())),
        icon: Avatar(name, size: 40),
      );
}

/// The round button beside the search. Dark while something is picked.
class _FilterButton extends StatelessWidget {
  const _FilterButton({required this.on, required this.onTap});

  final bool on;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Tooltip(
      message: 'Filter and sort',
      child: Material(
        key: const ValueKey('filter'),
        color: on ? scheme.onSurface : scheme.surfaceContainerLow,
        shape: const CircleBorder(),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: SizedBox(width: 54, height: 54, child: Icon(Icons.tune_rounded, size: 22, color: on ? scheme.surface : scheme.onSurface)),
        ),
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

/// Your latest save, across the whole top of the screen, behind the clock and battery too.
class _LatestPhoto extends StatelessWidget {
  const _LatestPhoto({required this.recipe, required this.first, required this.height, required this.corner, required this.onTap});

  final RecipeSummary recipe;

  /// Nothing was saved after it.
  final bool first;
  final double height;
  final Widget corner;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    const soft = TextStyle(fontFamily: bodyFont, fontSize: 14, fontWeight: FontWeight.w600, color: Color(0xE6FFFFFF));
    final minutes = minutesText(recipe.totalMinutes);
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light.copyWith(statusBarColor: Colors.transparent),
      child: GestureDetector(
        key: const ValueKey('latest'),
        onTap: onTap,
        behavior: HitTestBehavior.opaque,
        child: SizedBox(
          height: height,
          child: Stack(
            fit: StackFit.expand,
            children: [
              NetImage(recipe.image),
              // out of focus behind the name, as many covers have words written on them
              ShaderMask(
                blendMode: BlendMode.dstIn,
                shaderCallback: (area) => const LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  stops: [0.34, 0.56],
                  colors: [Color(0x00000000), Color(0xFF000000)],
                ).createShader(area),
                child: ImageFiltered(
                  imageFilter: ImageFilter.blur(sigmaX: 22, sigmaY: 22, tileMode: TileMode.clamp),
                  child: NetImage(recipe.image),
                ),
              ),
              const DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    stops: [0, 0.22, 0.36, 0.68, 1],
                    colors: [Color(0x800B1512), Color(0x000B1512), Color(0x000B1512), Color(0xC70B1512), Color(0xFA0B1512)],
                  ),
                ),
              ),
              Positioned(top: MediaQuery.paddingOf(context).top + 4, right: 12, child: corner),
              Positioned(
                left: 24,
                right: 24,
                bottom: 56,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(first ? 'Just saved' : 'Saved lately', style: soft.copyWith(color: Palette.saffronBright, fontWeight: FontWeight.w700)),
                    const SizedBox(height: 6),
                    Text(
                      recipe.title,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.displaySmall?.copyWith(color: Colors.white, height: 1.12),
                    ),
                    if (minutes.isNotEmpty || recipe.hasVideo) ...[
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          if (minutes.isNotEmpty) ...[
                            const Icon(Icons.schedule_rounded, size: 17, color: Color(0xE6FFFFFF)),
                            const SizedBox(width: 6),
                            Text(minutes, style: soft),
                            const SizedBox(width: 18),
                          ],
                          if (recipe.hasVideo) ...[
                            const Icon(Icons.play_circle_outline_rounded, size: 18, color: Color(0xE6FFFFFF)),
                            const SizedBox(width: 6),
                            const Text('Video', style: soft),
                          ],
                        ],
                      ),
                    ],
                  ],
                ),
              ),
              // the page slides over the photo with round corners
              Positioned(
                left: 0,
                right: 0,
                bottom: -1,
                height: 29,
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.surface,
                    borderRadius: const BorderRadius.vertical(top: Radius.circular(28)),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The other recipes, one under another: a small photo, the name, how long it takes. Two beside each other on a tablet.
class _RecipeList extends StatelessWidget {
  const _RecipeList({required this.recipes, required this.onTap, this.small = false});

  final List<RecipeSummary> recipes;
  final void Function(RecipeSummary) onTap;

  /// More on a screen, where there can be hundreds.
  final bool small;

  double get _photo => small ? 64 : 92;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final scaler = MediaQuery.textScalerOf(context);
    final words = scaler.scale(small ? 16 : 17) * 1.25 * 2 + 8 + scaler.scale(13) * 1.4 + 2;
    return SliverPadding(
      padding: const EdgeInsets.fromLTRB(12, 0, 12, 32),
      sliver: SliverGrid(
        gridDelegate: SliverGridDelegateWithMaxCrossAxisExtent(
          maxCrossAxisExtent: 620,
          crossAxisSpacing: 16,
          mainAxisExtent: (words > _photo ? words : _photo) + (small ? 12 : 20),
        ),
        delegate: SliverChildBuilderDelegate(
          (context, index) {
            final recipe = recipes[index];
            final minutes = minutesText(recipe.totalMinutes);
            return Material(
              type: MaterialType.transparency,
              child: InkWell(
                onTap: () => onTap(recipe),
                borderRadius: BorderRadius.circular(24),
                child: Padding(
                  padding: EdgeInsets.symmetric(horizontal: 8, vertical: small ? 6 : 10),
                  child: Row(
                    children: [
                      ClipRRect(
                        borderRadius: BorderRadius.circular(small ? 16 : 20),
                        child: SizedBox(width: _photo, height: _photo, child: NetImage(recipe.image)),
                      ),
                      const SizedBox(width: 18),
                      Expanded(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              recipe.title,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: theme.textTheme.titleMedium?.copyWith(fontSize: small ? 16 : 17, height: 1.25),
                            ),
                            if (minutes.isNotEmpty || recipe.hasVideo || recipe.favourite || recipe.stars != null) ...[
                              const SizedBox(height: 6),
                              Row(
                                children: [
                                  if (minutes.isNotEmpty) ...[Text(minutes, style: theme.textTheme.bodySmall), const SizedBox(width: 10)],
                                  if (recipe.hasVideo) ...[
                                    Icon(Icons.play_circle_outline_rounded, size: 17, color: scheme.onSurfaceVariant, semanticLabel: 'With video'),
                                    const SizedBox(width: 10),
                                  ],
                                  if (recipe.stars != null) ...[GivenStars(recipe.stars!), const SizedBox(width: 10)],
                                  if (recipe.favourite)
                                    Icon(Icons.favorite_rounded, size: 16, color: scheme.error, semanticLabel: 'Favourite'),
                                ],
                              ),
                            ],
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            );
          },
          childCount: recipes.length,
        ),
      ),
    );
  }
}
