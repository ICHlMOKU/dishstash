import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// Pick recipes from everything you can see. Returns the picked recipes, or null when closed.
class RecipePicker extends StatefulWidget {
  const RecipePicker({super.key, required this.title, this.multiple = false, this.exclude = const {}});

  final String title;
  final bool multiple;
  final Set<int> exclude;

  static Future<List<RecipeSummary>?> open(BuildContext context, {required String title, bool multiple = false, Set<int> exclude = const {}}) {
    return Navigator.of(context).push<List<RecipeSummary>>(
      MaterialPageRoute(builder: (_) => RecipePicker(title: title, multiple: multiple, exclude: exclude), fullscreenDialog: true),
    );
  }

  @override
  State<RecipePicker> createState() => _RecipePickerState();
}

class _RecipePickerState extends State<RecipePicker> {
  final _search = TextEditingController();
  Timer? _debounce;
  List<RecipeSummary>? _recipes;
  final Map<int, RecipeSummary> _picked = {};

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/recipes', query: {'q': _search.text.trim(), 'scope': 'all', 'sort': 'az'});
      if (!mounted) return;
      setState(() => _recipes = listOf(data, RecipeSummary.fromJson).where((r) => !widget.exclude.contains(r.id)).toList());
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  void _tap(RecipeSummary recipe) {
    if (!widget.multiple) {
      Navigator.pop(context, [recipe]);
      return;
    }
    setState(() {
      if (_picked.containsKey(recipe.id)) {
        _picked.remove(recipe.id);
      } else {
        _picked[recipe.id] = recipe;
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final recipes = _recipes;
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.title, style: Theme.of(context).textTheme.titleLarge),
        actions: [
          if (widget.multiple)
            Padding(
              padding: const EdgeInsets.only(right: 12),
              child: FilledButton(
                onPressed: _picked.isEmpty ? null : () => Navigator.pop(context, _picked.values.toList()),
                style: FilledButton.styleFrom(backgroundColor: Palette.saffron, foregroundColor: Palette.onSaffron),
                child: Text(_picked.isEmpty ? 'Add' : 'Add ${_picked.length}'),
              ),
            ),
        ],
      ),
      body: CustomScrollView(
        slivers: [
          SliverToBoxAdapter(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
              child: TextField(
                controller: _search,
                onChanged: (_) {
                  _debounce?.cancel();
                  _debounce = Timer(const Duration(milliseconds: 300), _load);
                },
                decoration: fieldDecoration(context, hint: 'Search recipes', prefix: const Icon(Icons.search)),
              ),
            ),
          ),
          if (recipes == null)
            const SliverFillRemaining(hasScrollBody: false, child: Center(child: CircularProgressIndicator()))
          else if (recipes.isEmpty)
            const SliverFillRemaining(
              hasScrollBody: false,
              child: EmptyState(icon: Icons.search_off, title: 'No recipes here', message: 'Save some recipes first, then come back.'),
            )
          else
            RecipeGrid(
              recipes: recipes,
              onTap: _tap,
              selectedIds: widget.multiple ? _picked.keys.toSet() : null,
            ),
        ],
      ),
    );
  }
}
