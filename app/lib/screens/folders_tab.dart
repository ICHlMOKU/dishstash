import 'package:material_ui/material_ui.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../state/app_state.dart';
import '../util/categories.dart';
import '../util/diets.dart';
import '../widgets/common.dart';
import 'folder_screen.dart';
import 'sorted_screen.dart';

/// Every way your recipes are put together: the folders you make (and ones shared with you), and below them the kinds
/// of dishes and the diets, which fill themselves.
class FoldersTab extends StatefulWidget {
  const FoldersTab({super.key});

  @override
  State<FoldersTab> createState() => _FoldersTabState();
}

class _FoldersTabState extends State<FoldersTab> {
  List<FolderSummary>? _folders;
  List<RecipeSummary> _recipes = const [];
  int _loadedVersion = -1;
  String? _error;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final version = AppScope.of(context).recipesVersion;
    if (version != _loadedVersion) {
      _loadedVersion = version;
      _load();
    }
  }

  Future<void> _load() => Future.wait([_loadFolders(), _loadRecipes()]);

  /// For the dishes and diets. Without it the folders still show.
  Future<void> _loadRecipes() async {
    try {
      final data = await AppScope.read(context).api.get('/api/recipes');
      if (mounted) setState(() => _recipes = listOf(data, RecipeSummary.fromJson));
    } on ApiException {
      // already in the log; the folders say when the server can't be reached
    }
  }

  Future<void> _loadFolders() async {
    try {
      final data = await AppScope.read(context).api.get('/api/folders');
      if (!mounted) return;
      setState(() {
        _folders = listOf(data, FolderSummary.fromJson);
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  Future<void> _create() async {
    final name = await askText(context, title: 'New folder', action: 'Create', hint: 'Weeknight dinners');
    if (name == null || !mounted) return;
    final state = AppScope.read(context);
    try {
      final created = await state.api.post('/api/folders', {'name': name}) as Map;
      await _load();
      if (!mounted) return;
      await _open((created['id'] as num).toInt());
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _open(int id) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => FolderScreen(folderId: id)));
    await _load();
  }

  void _show(SortedScreen screen) => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));

  @override
  Widget build(BuildContext context) {
    final folders = _folders;
    final categories = categoriesOf(_recipes);
    final diets = {for (final (id, count) in dietsOf(_recipes)) id: count};
    return Scaffold(
      body: RefreshIndicator(
        onRefresh: _load,
        child: CustomScrollView(
          slivers: [
            SliverSafeArea(
              bottom: false,
              sliver: SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(20, 16, 12, 12),
                  child: Row(
                    children: [
                      const Expanded(child: PageTitle('Folders')),
                      IconButton(tooltip: 'New folder', onPressed: _create, icon: const Icon(Icons.create_new_folder_outlined)),
                    ],
                  ),
                ),
              ),
            ),
            if (_error != null && folders == null)
              SliverFillRemaining(
                hasScrollBody: false,
                child: EmptyState(
                  icon: Icons.cloud_off_outlined,
                  title: "Can't load your folders",
                  message: _error!,
                  action: OutlinedButton(onPressed: _load, child: const Text('Try again')),
                ),
              )
            else if (folders == null)
              const SliverFillRemaining(hasScrollBody: false, child: Center(child: CircularProgressIndicator()))
            else ...[
              const _Heading('My folders'),
              SliverToBoxAdapter(
                child: SizedBox(
                  height: 206,
                  child: ListView(
                    key: const ValueKey('my-folders'),
                    scrollDirection: Axis.horizontal,
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    children: [
                      for (final folder in folders)
                        Padding(
                          padding: const EdgeInsets.only(right: 14),
                          child: SizedBox(width: 150, child: _FolderTile(folder: folder, onTap: () => _open(folder.id))),
                        ),
                      SizedBox(width: 150, child: _NewFolderTile(first: folders.isEmpty, onTap: _create)),
                    ],
                  ),
                ),
              ),
              if (categories.isNotEmpty) ...[
                const _Heading('By dish', 'Recipes go in by themselves'),
                _SortedGrid(
                  tiles: [for (final (id, count) in categories) (id, categoryNames[id]!, categoryPicture(id), count)],
                  onTap: (id) => _show(SortedScreen.category(id)),
                ),
              ],
              if (diets.isNotEmpty) ...[
                const _Heading('By diet', 'Worked out from the ingredients'),
                _SortedGrid(
                  // all of them, also the empty ones: a diet that isn't there looks forgotten
                  tiles: [for (final MapEntry(key: id, value: name) in dietNames.entries) (id, name, dietPicture(id), diets[id] ?? 0)],
                  onTap: (id) => _show(SortedScreen.diet(id)),
                ),
              ],
              const SliverToBoxAdapter(child: SizedBox(height: 32)),
            ],
          ],
        ),
      ),
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.title, [this.detail]);

  final String title;
  final String? detail;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return SliverToBoxAdapter(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 14, 20, 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: theme.textTheme.titleLarge),
            if (detail != null) Text(detail!, style: theme.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

/// The kinds of dishes, or the diets, two in a row: picture, name and how many recipes.
class _SortedGrid extends StatelessWidget {
  const _SortedGrid({required this.tiles, required this.onTap});

  /// Id, name, picture and how many recipes.
  final List<(String, String, String, int)> tiles;
  final ValueChanged<String> onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return SliverPadding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      sliver: SliverGrid(
        gridDelegate: SliverGridDelegateWithMaxCrossAxisExtent(
          maxCrossAxisExtent: 240,
          mainAxisSpacing: 10,
          crossAxisSpacing: 10,
          mainAxisExtent: 24 + MediaQuery.textScalerOf(context).scale(48),
        ),
        delegate: SliverChildBuilderDelegate(
          (context, index) {
            final (id, name, picture, count) = tiles[index];
            return Material(
              key: ValueKey('sorted-$id'),
              color: theme.colorScheme.surfaceContainerLow,
              borderRadius: BorderRadius.circular(18),
              clipBehavior: Clip.antiAlias,
              child: InkWell(
                onTap: () => onTap(id),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                  child: Row(
                    children: [
                      Image.asset(picture, width: 38, height: 38, excludeFromSemantics: true),
                      const SizedBox(width: 10),
                      Expanded(
                        // one long word gets a little smaller instead of breaking in two
                        child: name.contains(' ')
                            ? Text(name, maxLines: 2, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleSmall?.copyWith(height: 1.2))
                            : FittedBox(
                                fit: BoxFit.scaleDown,
                                alignment: Alignment.centerLeft,
                                child: Text(name, maxLines: 1, style: theme.textTheme.titleSmall?.copyWith(height: 1.2)),
                              ),
                      ),
                      const SizedBox(width: 6),
                      Text('$count', style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w700)),
                    ],
                  ),
                ),
              ),
            );
          },
          childCount: tiles.length,
        ),
      ),
    );
  }
}

/// The last tile among your folders: makes a new one.
class _NewFolderTile extends StatelessWidget {
  const _NewFolderTile({required this.first, required this.onTap});

  /// There are no folders yet, so it says what they're for.
  final bool first;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return GestureDetector(
      key: const ValueKey('new-folder'),
      onTap: onTap,
      behavior: HitTestBehavior.opaque,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Container(
              decoration: BoxDecoration(color: scheme.primaryContainer, borderRadius: BorderRadius.circular(18)),
              alignment: Alignment.center,
              child: Icon(Icons.create_new_folder_outlined, size: 36, color: scheme.onPrimaryContainer),
            ),
          ),
          const SizedBox(height: 8),
          Text('New folder', maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleLarge?.copyWith(fontSize: 17)),
          Text(first ? 'Your own, to share too' : 'For anything you like', maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodySmall),
        ],
      ),
    );
  }
}

class _FolderTile extends StatelessWidget {
  const _FolderTile({required this.folder, required this.onTap});

  final FolderSummary folder;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final covers = folder.covers;
    Widget cover;
    if (covers.isEmpty) {
      cover = Container(
        color: theme.colorScheme.primaryContainer,
        alignment: Alignment.center,
        child: Icon(Icons.folder_outlined, size: 40, color: theme.colorScheme.onPrimaryContainer),
      );
    } else {
      cover = NetImage(covers.first);
    }
    final detail = [
      '${folder.recipeCount} recipe${folder.recipeCount == 1 ? '' : 's'}',
      if (!folder.isOwner) 'from ${folder.ownerName}' else if (folder.shared) 'shared',
    ].join('  ·  ');
    return GestureDetector(
      onTap: onTap,
      behavior: HitTestBehavior.opaque,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // the picture takes whatever height the name and count leave, so the tile always fits its space
          Expanded(child: ClipRRect(borderRadius: BorderRadius.circular(18), child: cover)),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: Text(folder.name, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleLarge?.copyWith(fontSize: 17)),
              ),
              if (folder.shared || !folder.isOwner) Icon(Icons.group_outlined, size: 18, color: theme.colorScheme.onSurfaceVariant),
            ],
          ),
          Text(detail, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodySmall),
        ],
      ),
    );
  }
}
