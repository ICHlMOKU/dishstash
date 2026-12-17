import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';
import '../widgets/import_jobs.dart';
import 'add_sheet.dart';
import 'recipe_screen.dart';
import 'settings_screen.dart';

/// Every recipe you've saved, newest first, with search.
class RecipesTab extends StatefulWidget {
  const RecipesTab({super.key});

  @override
  State<RecipesTab> createState() => _RecipesTabState();
}

class _RecipesTabState extends State<RecipesTab> {
  final _search = TextEditingController();
  Timer? _debounce;
  List<RecipeSummary>? _recipes;
  String _sort = 'new';
  int _loadedVersion = -1;
  String? _error;

  static const _sorts = {'new': 'Newest', 'old': 'Oldest', 'az': 'A to Z', 'quick': 'Quickest'};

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
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 300), _load);
  }

  Future<void> _open(RecipeSummary recipe) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: recipe.id)));
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final theme = Theme.of(context);
    final recipes = _recipes;
    final searching = _search.text.trim().isNotEmpty;
    return Scaffold(
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => showAddSheet(context),
        backgroundColor: Palette.saffron,
        foregroundColor: Palette.onSaffron,
        icon: const Icon(Icons.add),
        label: const Text('Add recipe'),
      ),
      body: RefreshIndicator(
        onRefresh: () async {
          await Future.wait([_load(), state.loadJobs()]);
        },
        child: CustomScrollView(
          slivers: [
            SliverSafeArea(
              bottom: false,
              sliver: SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(20, 16, 12, 4),
                  child: Row(
                    children: [
                      const Expanded(child: PageTitle('Recipes')),
                      PopupMenuButton<String>(
                        tooltip: 'Sort',
                        icon: const Icon(Icons.swap_vert),
                        initialValue: _sort,
                        onSelected: (value) {
                          setState(() => _sort = value);
                          _load();
                        },
                        itemBuilder: (context) => [
                          for (final entry in _sorts.entries) PopupMenuItem(value: entry.key, child: Text(entry.value)),
                        ],
                      ),
                      IconButton(
                        tooltip: 'Settings',
                        onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const SettingsScreen())),
                        icon: Avatar(state.user?.displayName ?? '', size: 32),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
                child: TextField(
                  controller: _search,
                  onChanged: _onSearch,
                  textInputAction: TextInputAction.search,
                  decoration: fieldDecoration(
                    context,
                    hint: 'Search recipes or ingredients',
                    prefix: const Icon(Icons.search),
                    suffix: searching
                        ? IconButton(
                            icon: const Icon(Icons.close),
                            onPressed: () {
                              _search.clear();
                              _load();
                              setState(() {});
                            },
                          )
                        : null,
                  ),
                ),
              ),
            ),
            const SliverToBoxAdapter(child: ImportJobsStrip()),
            if (_error != null && recipes == null)
              SliverFillRemaining(
                hasScrollBody: false,
                child: EmptyState(
                  icon: Icons.cloud_off_outlined,
                  title: "Can't load your recipes",
                  message: _error!,
                  action: OutlinedButton(onPressed: _load, child: const Text('Try again')),
                ),
              )
            else if (recipes == null)
              const SliverFillRemaining(hasScrollBody: false, child: Center(child: CircularProgressIndicator()))
            else if (recipes.isEmpty)
              SliverFillRemaining(
                hasScrollBody: false,
                child: searching
                    ? EmptyState(icon: Icons.search_off, title: 'Nothing found', message: 'No recipe matches "${_search.text.trim()}".')
                    : EmptyState(
                        icon: Icons.ios_share,
                        title: 'Save your first recipe',
                        message: 'In Instagram, TikTok or your browser, tap Share and pick Dishstash. Or tap Add recipe to paste a link, scan a page or write one.',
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
                  padding: const EdgeInsets.fromLTRB(20, 4, 20, 10),
                  child: Text(
                    '${recipes.length} recipe${recipes.length == 1 ? '' : 's'}',
                    style: theme.textTheme.bodySmall,
                  ),
                ),
              ),
              RecipeGrid(recipes: recipes, onTap: _open),
            ],
          ],
        ),
      ),
    );
  }
}
