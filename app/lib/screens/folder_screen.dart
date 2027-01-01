import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';
import '../widgets/people_sheet.dart';
import '../widgets/print_page.dart';
import 'add_sheet.dart';
import 'recipe_picker.dart';
import 'recipe_screen.dart';

/// One folder: its recipes, who it's shared with, and adding more.
class FolderScreen extends StatefulWidget {
  const FolderScreen({super.key, required this.folderId});

  final int folderId;

  @override
  State<FolderScreen> createState() => _FolderScreenState();
}

class _FolderScreenState extends State<FolderScreen> {
  FolderDetail? _folder;
  String? _error;
  int _loadedVersion = -1;

  String get _path => '/api/folders/${widget.folderId}';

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
      final data = await AppScope.read(context).api.get(_path);
      if (!mounted) return;
      setState(() {
        _folder = FolderDetail.fromJson(Map<String, dynamic>.from(data as Map));
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  Future<void> _add() async {
    final folder = _folder;
    if (folder == null) return;
    final choice = await openSheet<String>(context, (sheet) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Text('Add to ${folder.name}', style: Theme.of(sheet).textTheme.headlineSmall),
              ),
              SheetOption(
                icon: Icons.collections_bookmark_outlined,
                label: 'From your recipes',
                detail: 'Pick recipes you already saved',
                onTap: () => Navigator.pop(sheet, 'existing'),
              ),
              SheetOption(
                icon: Icons.add_link,
                label: 'A new recipe',
                detail: 'Paste a link, scan a page or write one',
                onTap: () => Navigator.pop(sheet, 'new'),
              ),
              const SizedBox(height: 12),
            ],
          ),
        ));
    if (choice == null || !mounted) return;
    if (choice == 'new') {
      await showAddSheet(context, folderId: widget.folderId);
      return;
    }
    final api = AppScope.read(context).api;
    final state = AppScope.read(context);
    final picked = await RecipePicker.open(
      context,
      title: 'Add recipes',
      multiple: true,
      exclude: folder.recipes.map((r) => r.id).toSet(),
    );
    if (picked == null || picked.isEmpty) return;
    try {
      for (final recipe in picked) {
        await api.post('$_path/recipes', {'recipe_id': recipe.id});
      }
      state.recipesChanged();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _removeRecipe(RecipeSummary recipe) async {
    final folder = _folder;
    if (folder == null || !recipe.canRemove) return;
    final sure = await confirm(
      context,
      title: 'Take it out of ${folder.name}?',
      message: '"${recipe.title}" stays in your recipes.',
      action: 'Take out',
    );
    if (!sure || !mounted) return;
    final state = AppScope.read(context);
    try {
      await state.api.delete('$_path/recipes/${recipe.id}');
      state.recipesChanged();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _menu(String value) async {
    final folder = _folder;
    if (folder == null) return;
    final state = AppScope.read(context);
    try {
      switch (value) {
        case 'people':
          final left = await showPeople(context,
              path: _path, name: folder.name, what: 'folder', people: folder.members, isOwner: folder.isOwner);
          if (left) {
            state.recipesChanged();
            if (mounted) Navigator.of(context).pop();
          } else {
            await _load();
          }
        case 'print':
          await printPage(context, '$_path/print');
        case 'rename':
          final name = await askText(context, title: 'Rename folder', action: 'Save', initial: folder.name);
          if (name == null) return;
          await state.api.put(_path, {'name': name});
          state.recipesChanged();
        case 'delete':
          final sure = await confirm(
            context,
            title: 'Delete ${folder.name}?',
            message: 'The folder goes, but the recipes stay in your recipes.',
            action: 'Delete',
            danger: true,
          );
          if (!sure) return;
          await state.api.delete(_path);
          state.recipesChanged();
          if (mounted) Navigator.of(context).pop();
      }
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final folder = _folder;
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(folder?.name ?? '', style: theme.textTheme.titleLarge),
        actions: [
          if (folder != null && folder.isOwner)
            IconButton(
              tooltip: 'Invite someone',
              icon: const Icon(Icons.person_add_alt),
              onPressed: () => shareInvite(context, _path, folder.name, 'recipe folder'),
            ),
          if (folder != null)
            PopupMenuButton<String>(
              onSelected: _menu,
              itemBuilder: (_) => [
                const PopupMenuItem(value: 'people', child: Text('Who can see this')),
                if (folder.recipes.isNotEmpty) const PopupMenuItem(value: 'print', child: Text('Print as a cookbook')),
                if (folder.isOwner) const PopupMenuItem(value: 'rename', child: Text('Rename')),
                if (folder.isOwner) const PopupMenuItem(value: 'delete', child: Text('Delete folder')),
              ],
            ),
        ],
      ),
      floatingActionButton: folder == null
          ? null
          : FloatingActionButton.extended(
              onPressed: _add,
              backgroundColor: Palette.saffron,
              foregroundColor: Palette.onSaffron,
              icon: const Icon(Icons.add),
              label: const Text('Add'),
            ),
      body: folder == null
          ? Center(
              child: _error == null
                  ? const CircularProgressIndicator()
                  : EmptyState(
                      icon: Icons.cloud_off_outlined,
                      title: "Can't open this folder",
                      message: _error!,
                      action: OutlinedButton(onPressed: _load, child: const Text('Try again')),
                    ),
            )
          : RefreshIndicator(
              onRefresh: _load,
              child: CustomScrollView(
                slivers: [
                  if (folder.members.length > 1)
                    SliverToBoxAdapter(
                      child: InkWell(
                        onTap: () => _menu('people'),
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(20, 4, 20, 12),
                          child: Row(
                            children: [
                              for (final person in folder.members.take(4))
                                Padding(padding: const EdgeInsets.only(right: 4), child: Avatar(person.displayName, size: 28)),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  'Shared with ${folder.members.length - 1} ${folder.members.length == 2 ? 'person' : 'people'}',
                                  style: theme.textTheme.bodySmall,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  if (folder.recipes.isEmpty)
                    SliverFillRemaining(
                      hasScrollBody: false,
                      child: EmptyState(
                        icon: Icons.bookmark_add_outlined,
                        title: 'Nothing in here yet',
                        message: 'Add recipes you saved, or save new ones straight into this folder.',
                        action: FilledButton.icon(onPressed: _add, icon: const Icon(Icons.add), label: const Text('Add recipes')),
                      ),
                    )
                  else
                    RecipeGrid(
                      recipes: folder.recipes,
                      onTap: (recipe) => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: recipe.id))),
                      onLongPress: _removeRecipe,
                    ),
                ],
              ),
            ),
    );
  }
}
