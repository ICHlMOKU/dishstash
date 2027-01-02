import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:image_picker/image_picker.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/format.dart';
import '../util/pantry.dart';
import '../widgets/category_sheet.dart';
import '../widgets/common.dart';
import '../widgets/plan_day_picker.dart';
import 'recipe_edit_screen.dart';
import 'recipe_screen.dart';

/// The things you can do with a recipe from its screen.
class RecipeActions {
  RecipeActions({required this.context, required this.recipe, required this.onChanged, required this.onReload, this.language, this.onPrint});

  final BuildContext context;
  final Recipe recipe;
  final void Function(Recipe) onChanged;
  final Future<void> Function() onReload;

  /// The translation being read: groceries go on the list in its words. Null for the recipe as written.
  final String? language;

  final VoidCallback? onPrint;

  AppState get _state => AppScope.read(context);

  Future<void> share() async {
    if (!recipe.canEdit && recipe.shareToken == null) {
      final whose = recipe.ownerName.isEmpty ? "someone else's" : "${recipe.ownerName}'s";
      showMessage(context, 'This is $whose recipe, so only they can make a link. Save a copy (in the ⋮ menu) and share that.');
      return;
    }
    final api = _state.api;
    try {
      final result = await api.post('/api/recipes/${recipe.id}/share') as Map;
      await Native.shareText('${recipe.title}\n${result['url']}', subject: recipe.title);
      await onReload();
    } catch (e) {
      if (context.mounted) showError(context, e);
    }
  }

  Widget moreMenu() {
    return PopupMenuButton<String>(
      tooltip: 'More',
      icon: const Icon(Icons.more_vert),
      onSelected: _onMenu,
      itemBuilder: (_) => [
        if (recipe.canEdit) const PopupMenuItem(value: 'edit', child: Text('Edit recipe')),
        if (recipe.canEdit) const PopupMenuItem(value: 'fill', child: Text('Paste the recipe')),
        if (recipe.canEdit) const PopupMenuItem(value: 'photo', child: Text('Change photo')),
        if (!recipe.canEdit) const PopupMenuItem(value: 'copy', child: Text('Save a copy to my recipes')),
        if (onPrint != null) const PopupMenuItem(value: 'print', child: Text('Print or save as PDF')),
        if (recipe.sourceUrl.isNotEmpty) const PopupMenuItem(value: 'source', child: Text('Open the original')),
        if (recipe.canEdit && recipe.shareToken != null) const PopupMenuItem(value: 'unshare', child: Text('Turn off the share link')),
        if (recipe.canEdit && recipe.video != null) const PopupMenuItem(value: 'video', child: Text('Remove video')),
        if (recipe.canEdit) const PopupMenuItem(value: 'delete', child: Text('Delete recipe')),
      ],
    );
  }

  Future<void> _onMenu(String value) async {
    final state = _state;
    final api = state.api;
    try {
      switch (value) {
        case 'edit':
          final changed = await Navigator.of(context).push<bool>(
            MaterialPageRoute(builder: (_) => RecipeEditScreen(recipe: recipe)),
          );
          if (changed == true) {
            await onReload();
            state.recipesChanged();
          }
        case 'fill':
          await fill();
        case 'photo':
          final file = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 2000, imageQuality: 88);
          if (file == null) return;
          await api.upload('/api/recipes/${recipe.id}/image', 'file', [UploadFile(await file.readAsBytes(), file.name)]);
          await onReload();
          state.recipesChanged();
        case 'copy':
          final result = await api.post('/api/recipes/${recipe.id}/copy') as Map;
          state.recipesChanged();
          if (!context.mounted) return;
          showMessage(context, 'Saved a copy you can edit.');
          await Navigator.of(context).pushReplacement(
            MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: (result['id'] as num).toInt())),
          );
        case 'print':
          onPrint?.call();
        case 'source':
          await Native.openUrl(recipe.sourceUrl);
        case 'unshare':
          await api.delete('/api/recipes/${recipe.id}/share');
          await onReload();
          if (context.mounted) showMessage(context, 'The share link no longer works.');
        case 'video':
          final sure = await confirm(
            context,
            title: 'Remove the video?',
            message: 'The recipe stays. Its saved video is deleted to free up space; the original post still has it.',
            action: 'Remove',
            danger: true,
          );
          if (!sure) return;
          await api.delete('/api/recipes/${recipe.id}/video');
          await onReload();
          if (context.mounted) showMessage(context, 'Video removed.');
        case 'delete':
          final sure = await confirm(
            context,
            title: 'Delete this recipe?',
            message: 'It will be removed from your recipes, folders and meal plan.',
            action: 'Delete',
            danger: true,
          );
          if (!sure) return;
          await api.delete('/api/recipes/${recipe.id}');
          state.recipesChanged();
          if (context.mounted) Navigator.of(context).pop();
      }
    } catch (e) {
      if (context.mounted) showError(context, e);
    }
  }

  /// Puts a pasted recipe into this one, such as the one a creator sends to who comments. The video, photo and link stay.
  Future<void> fill() async {
    final state = _state;
    final how = await openSheet<String>(
      context,
      (sheet) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 4),
              child: Text('Put in the recipe', style: Theme.of(sheet).textTheme.headlineSmall),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Text('The video, photo and link stay.', style: Theme.of(sheet).textTheme.bodyMedium),
            ),
            SheetOption(
              icon: Icons.content_paste,
              label: 'Paste what you copied',
              detail: 'The message, or the link in it',
              onTap: () => Navigator.pop(sheet, 'text'),
            ),
            SheetOption(
              icon: Icons.photo_library_outlined,
              label: 'Use screenshots',
              detail: "When the message can't be copied. Up to 6, in any order",
              onTap: () => Navigator.pop(sheet, 'photos'),
            ),
            const SizedBox(height: 12),
          ],
        ),
      ),
    );
    if (how == null || !context.mounted) return;
    String? text;
    final photos = <UploadFile>[];
    if (how == 'text') {
      text = await askText(
        context,
        title: 'Paste the recipe',
        action: 'Put it in',
        hint: 'The recipe they sent you, or the link to it',
        maxLines: 12,
      );
      if (text == null) return;
    } else {
      // as sharp as they are: small letters have to stay readable
      for (final file in (await ImagePicker().pickMultiImage()).take(6)) {
        photos.add(UploadFile(await file.readAsBytes(), file.name.isEmpty ? 'screenshot.png' : file.name));
      }
      if (photos.isEmpty) return;
    }
    if (!context.mounted) return;
    final messenger = ScaffoldMessenger.of(context);
    final navigator = Navigator.of(context, rootNavigator: true);
    unawaited(showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (_) => const PopScope(
        canPop: false,
        child: AlertDialog(
          content: Row(children: [CircularProgressIndicator(), SizedBox(width: 20), Expanded(child: Text('Reading the recipe…'))]),
        ),
      ),
    ));
    final Recipe filled;
    try {
      const patience = Duration(minutes: 4);
      final answer = text != null
          ? await state.api.post('/api/recipes/${recipe.id}/fill', {'text': text}, patience)
          : await state.api.upload('/api/recipes/${recipe.id}/fill/photos', 'files', photos, timeout: patience);
      filled = Recipe.fromJson((answer as Map).cast<String, dynamic>());
    } finally {
      navigator.pop();
    }
    onChanged(filled);
    state.recipesChanged();
    final put = 'Put in ${_count(filled.ingredients.length, 'ingredient')} and ${_count(filled.steps.length, 'step')}.';
    if (recipe.ingredients.isNotEmpty || recipe.steps.isNotEmpty) {
      showOffer(messenger, put, label: 'Undo', onPressed: () => _putBack(state));
    } else {
      messenger.hideCurrentSnackBar();
      messenger.showSnackBar(SnackBar(content: Text(put), behavior: SnackBarBehavior.floating));
    }
  }

  static String _count(int n, String what) => n == 1 ? '1 $what' : '$n ${what}s';

  Future<void> _putBack(AppState state) async {
    try {
      final before = await state.api.put('/api/recipes/${recipe.id}', {
        'title': recipe.title,
        'description': recipe.description,
        'servings': recipe.servings,
        'prep_minutes': recipe.prepMinutes,
        'cook_minutes': recipe.cookMinutes,
        'total_minutes': recipe.totalMinutes,
        'ingredients': [for (final line in recipe.ingredients) line.toJson()],
        'steps': [for (final line in recipe.steps) line.toJson()],
        'notes': recipe.notes,
      }) as Map;
      onChanged(Recipe.fromJson(before.cast<String, dynamic>()));
      state.recipesChanged();
    } catch (e) {
      if (context.mounted) showError(context, e);
    }
  }

  /// Adds the picked ingredients (or all of them) to a grocery list. True when they were added.
  Future<bool> addToGroceries(double factor, List<int>? indexes) async {
    if (recipe.ingredients.isEmpty) {
      showMessage(context, 'This recipe has no ingredients to add.');
      return false;
    }
    final api = _state.api;
    try {
      final lists = listOf(await api.get('/api/lists'), GroceryListSummary.fromJson);
      if (lists.isEmpty || !context.mounted) return false;
      var target = lists.first;
      if (lists.length > 1) {
        final picked = await openSheet<GroceryListSummary>(context, (sheet) {
          return SafeArea(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                  child: Text('Add to which list?', style: Theme.of(sheet).textTheme.headlineSmall),
                ),
                for (final list in lists)
                  SheetOption(
                    icon: list.shared ? Icons.group_outlined : Icons.shopping_basket_outlined,
                    label: list.name,
                    detail: '${list.openCount} to buy',
                    onTap: () => Navigator.pop(sheet, list),
                  ),
                const SizedBox(height: 12),
              ],
            ),
          );
        });
        if (picked == null) return false;
        target = picked;
      }
      final result = await api.post('/api/lists/${target.id}/recipes', {
        'recipe_id': recipe.id,
        'factor': factor,
        'indexes': indexes,
        if (language != null) 'language': language,
      }) as Map;
      final added = result['added'] as int? ?? 0;
      if (context.mounted) showMessage(context, 'Added ${added == 1 ? '1 item' : '$added items'} to ${target.name}.${stayedOff(result['at_home'])}');
      return true;
    } catch (e) {
      if (context.mounted) showError(context, e);
      return false;
    }
  }

  Future<void> addToPlan() async {
    final state = _state;
    final result = await openSheet<(DateTime, String)>(context, (_) => const PlanDayPicker(title: 'Add to your plan'));
    if (result == null || !context.mounted) return;
    final (day, slot) = result;
    try {
      await state.api.post('/api/plan', {'day': dayKey(day), 'slot': slot, 'recipe_id': recipe.id});
      state.recipesChanged();
      if (context.mounted) showMessage(context, 'Planned for $slot, ${dayLabel(day)}.');
    } catch (e) {
      if (context.mounted) showError(context, e);
    }
  }

  Future<void> chooseFolders() async {
    final state = _state;
    await openSheet<void>(context, (_) => _FolderPicker(recipe: recipe));
    await onReload();
    state.recipesChanged();
  }

  Future<void> chooseCategory() async {
    final state = _state;
    final category = await pickCategory(context, current: recipe.category, picked: recipe.categoryPicked);
    if (category == null || (category == recipe.category && recipe.categoryPicked)) return;
    try {
      await state.api.put('/api/recipes/${recipe.id}/category', {'category': category});
      await onReload();
      state.recipesChanged();
    } catch (e) {
      if (context.mounted) showError(context, e);
    }
  }

  Future<void> chooseDiets() async {
    final state = _state;
    final picked = await pickDiets(context, current: recipe.diets ?? const [], picked: recipe.dietsPicked);
    if (picked == null) return;
    try {
      await state.api.put('/api/recipes/${recipe.id}/diets', {'diets': picked.byDishstash ? null : picked.diets});
      await onReload();
      state.recipesChanged();
    } catch (e) {
      if (context.mounted) showError(context, e);
    }
  }

  Future<void> makeCheaper() async {
    final state = _state;
    final applied = await openSheet<Recipe>(context, (_) => _CheaperSheet(recipe: recipe));
    if (applied == null || !context.mounted) return;
    if (applied.id == recipe.id) {
      onChanged(applied);
    } else {
      state.recipesChanged();
      await Navigator.of(context).pushReplacement(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: applied.id)));
    }
  }
}

class _FolderPicker extends StatefulWidget {
  const _FolderPicker({required this.recipe});

  final Recipe recipe;

  @override
  State<_FolderPicker> createState() => _FolderPickerState();
}

class _FolderPickerState extends State<_FolderPicker> {
  List<FolderSummary>? _folders;
  late final Set<int> _inside = widget.recipe.folders.map((f) => f.id).toSet();

  /// Folder → your own copy that went in, when the recipe is someone else's.
  final Map<int, int> _copies = {};

  Future<void> _put(int folder, String name) async {
    final state = AppScope.read(context);
    final answer = await state.api.post('/api/folders/$folder/recipes', {'recipe_id': widget.recipe.id});
    if (answer is! Map || answer['copied'] != true) return;
    _copies[folder] = (answer['recipe_id'] as num).toInt();
    state.recipesChanged();
    if (mounted) showMessage(context, "This is ${widget.recipe.ownerName}'s recipe, so your own copy is in $name.");
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/folders');
      if (mounted) setState(() => _folders = listOf(data, FolderSummary.fromJson));
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _toggle(FolderSummary folder, bool add) async {
    final api = AppScope.read(context).api;
    setState(() => add ? _inside.add(folder.id) : _inside.remove(folder.id));
    try {
      if (add) {
        await _put(folder.id, folder.name);
      } else {
        await api.delete('/api/folders/${folder.id}/recipes/${_copies[folder.id] ?? widget.recipe.id}');
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => add ? _inside.remove(folder.id) : _inside.add(folder.id));
      showError(context, e);
    }
  }

  Future<void> _newFolder() async {
    final name = await askText(context, title: 'New folder', action: 'Create', hint: 'Weeknight dinners');
    if (name == null || !mounted) return;
    final api = AppScope.read(context).api;
    try {
      final created = await api.post('/api/folders', {'name': name}) as Map;
      final id = (created['id'] as num).toInt();
      if (!mounted) return;
      await _put(id, name);
      _inside.add(id);
      await _load();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final folders = _folders;
    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.75),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Text('Folders', style: theme.textTheme.headlineSmall),
            ),
            if (folders == null)
              const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()))
            else
              Flexible(
                child: ListView(
                  shrinkWrap: true,
                  children: [
                    for (final folder in folders)
                      CheckboxListTile(
                        value: _inside.contains(folder.id),
                        onChanged: (value) => _toggle(folder, value ?? false),
                        title: Text(folder.name),
                        subtitle: folder.shared ? Text('Shared · ${folder.recipeCount} recipes') : Text('${folder.recipeCount} recipes'),
                        activeColor: Palette.saffron,
                        checkColor: Palette.onSaffron,
                      ),
                  ],
                ),
              ),
            SheetOption(icon: Icons.create_new_folder_outlined, label: 'New folder', onTap: _newFolder),
            const SizedBox(height: 8),
          ],
        ),
      ),
    );
  }
}

class _CheaperSheet extends StatefulWidget {
  const _CheaperSheet({required this.recipe});

  final Recipe recipe;

  @override
  State<_CheaperSheet> createState() => _CheaperSheetState();
}

class _CheaperSheetState extends State<_CheaperSheet> {
  List<Swap>? _swaps;
  final Set<int> _chosen = {};
  String? _error;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.post('/api/recipes/${widget.recipe.id}/cheaper') as Map;
      final swaps = listOf(data['swaps'], Swap.fromJson);
      if (!mounted) return;
      setState(() {
        _swaps = swaps;
        _chosen.addAll(swaps.map((s) => s.index));
      });
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  Future<void> _apply() async {
    final api = AppScope.read(context).api;
    setState(() => _saving = true);
    try {
      var id = widget.recipe.id;
      if (!widget.recipe.canEdit) {
        final copy = await api.post('/api/recipes/$id/copy') as Map;
        id = (copy['id'] as num).toInt();
      }
      final chosen = _swaps!.where((s) => _chosen.contains(s.index)).map((s) => {'index': s.index, 'replacement': s.replacement}).toList();
      final data = await api.post('/api/recipes/$id/cheaper/apply', {'swaps': chosen});
      if (!mounted) return;
      Navigator.pop(context, Recipe.fromJson(Map<String, dynamic>.from(data as Map)));
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final swaps = _swaps;
    Widget body;
    if (_error != null) {
      body = Padding(padding: const EdgeInsets.all(20), child: Text(_error!, style: theme.textTheme.bodyMedium));
    } else if (swaps == null) {
      body = Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          children: [
            const CircularProgressIndicator(),
            const SizedBox(height: 16),
            Text('Looking for cheaper ingredients. This can take a minute.', textAlign: TextAlign.center, style: theme.textTheme.bodyMedium),
          ],
        ),
      );
    } else if (swaps.isEmpty) {
      body = Padding(
        padding: const EdgeInsets.all(20),
        child: Text('This recipe is already good value. No cheaper swaps found.', style: theme.textTheme.bodyMedium),
      );
    } else {
      body = Flexible(
        child: ListView(
          shrinkWrap: true,
          children: [
            for (final swap in swaps)
              SwitchListTile(
                value: _chosen.contains(swap.index),
                onChanged: (on) => setState(() => on ? _chosen.add(swap.index) : _chosen.remove(swap.index)),
                activeThumbColor: Palette.saffron,
                title: Text(swap.replacement, style: theme.textTheme.titleMedium),
                subtitle: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(swap.original, style: theme.textTheme.bodySmall?.copyWith(decoration: TextDecoration.lineThrough)),
                    if (swap.reason.isNotEmpty) Text(swap.reason, style: theme.textTheme.bodySmall),
                  ],
                ),
              ),
          ],
        ),
      );
    }
    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.8),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 4),
              child: Text('Make it cheaper', style: theme.textTheme.headlineSmall),
            ),
            body,
            if (swaps != null && swaps.isNotEmpty)
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 16),
                child: FilledButton(
                  style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
                  onPressed: _chosen.isEmpty || _saving ? null : _apply,
                  child: Text(widget.recipe.canEdit
                      ? 'Use ${_chosen.length} swap${_chosen.length == 1 ? '' : 's'}'
                      : 'Save a copy with ${_chosen.length} swap${_chosen.length == 1 ? '' : 's'}'),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
