import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';
import 'folder_screen.dart';

/// Your folders, and folders other people shared with you.
class FoldersTab extends StatefulWidget {
  const FoldersTab({super.key});

  @override
  State<FoldersTab> createState() => _FoldersTabState();
}

class _FoldersTabState extends State<FoldersTab> {
  List<FolderSummary>? _folders;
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

  Future<void> _load() async {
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

  @override
  Widget build(BuildContext context) {
    final folders = _folders;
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
            else if (folders.isEmpty)
              SliverFillRemaining(
                hasScrollBody: false,
                child: EmptyState(
                  icon: Icons.folder_open_outlined,
                  title: 'Sort recipes into folders',
                  message: 'Make folders like "Weeknight dinners" or "Baking", and share them with family so you all add to the same one.',
                  action: FilledButton.icon(onPressed: _create, icon: const Icon(Icons.add), label: const Text('New folder')),
                ),
              )
            else
              SliverPadding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 32),
                sliver: SliverGrid(
                  gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                    maxCrossAxisExtent: 240,
                    mainAxisSpacing: 20,
                    crossAxisSpacing: 14,
                    childAspectRatio: 0.78,
                  ),
                  delegate: SliverChildBuilderDelegate(
                    (context, index) => _FolderTile(folder: folders[index], onTap: () => _open(folders[index].id)),
                    childCount: folders.length,
                  ),
                ),
              ),
          ],
        ),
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
    Widget mosaic;
    if (covers.isEmpty) {
      mosaic = Container(
        color: theme.colorScheme.primaryContainer,
        alignment: Alignment.center,
        child: Icon(Icons.folder_outlined, size: 40, color: theme.colorScheme.onPrimaryContainer),
      );
    } else if (covers.length < 4) {
      mosaic = NetImage(covers.first);
    } else {
      mosaic = GridView.count(
        crossAxisCount: 2,
        physics: const NeverScrollableScrollPhysics(),
        padding: EdgeInsets.zero,
        mainAxisSpacing: 2,
        crossAxisSpacing: 2,
        children: [for (final cover in covers.take(4)) NetImage(cover)],
      );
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
          Expanded(child: ClipRRect(borderRadius: BorderRadius.circular(18), child: mosaic)),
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
