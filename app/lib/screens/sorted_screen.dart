import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../util/categories.dart';
import '../util/diets.dart';
import '../widgets/category_sheet.dart';
import '../widgets/common.dart';
import '../widgets/quick_scroll.dart';
import 'recipe_screen.dart';

/// Every recipe of one kind of dish, or that fits one diet. The pills on top narrow it down by the other: the keto
/// ones among the sauces, or the sauces among what's keto.
class SortedScreen extends StatefulWidget {
  const SortedScreen.category(String this.category, {super.key}) : diet = null;

  const SortedScreen.diet(String this.diet, {super.key}) : category = null;

  final String? category;
  final String? diet;

  @override
  State<SortedScreen> createState() => _SortedScreenState();
}

class _SortedScreenState extends State<SortedScreen> {
  List<RecipeSummary>? _recipes;
  String? _error;
  String? _within;
  int _loadedVersion = -1;

  bool get _byDish => widget.category != null;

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
      final data = await AppScope.read(context).api.get('/api/recipes');
      if (!mounted) return;
      setState(() {
        _recipes = listOf(data, RecipeSummary.fromJson)
            .where((recipe) => _byDish ? recipe.category == widget.category : recipe.diets.contains(widget.diet))
            .toList();
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final recipes = _recipes;
    final name = _byDish ? categoryNames[widget.category]! : dietNames[widget.diet]!;
    final others = recipes == null ? const <(String, int)>[] : (_byDish ? dietsOf(recipes) : categoriesOf(recipes));
    final within = others.any((other) => other.$1 == _within) ? _within : null;
    final shown = within == null
        ? recipes
        : recipes?.where((recipe) => _byDish ? recipe.diets.contains(within) : recipe.category == within).toList();
    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            Image.asset(
              _byDish ? categoryPicture(widget.category!) : dietPicture(widget.diet!),
              width: 30,
              height: 30,
              excludeFromSemantics: true,
            ),
            const SizedBox(width: 10),
            Flexible(child: Text(name, overflow: TextOverflow.ellipsis)),
            if (shown != null) ...[
              const SizedBox(width: 10),
              Text('${shown.length}', style: theme.textTheme.titleSmall?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
            ],
          ],
        ),
      ),
      body: shown == null
          ? Center(
              child: _error == null
                  ? const CircularProgressIndicator()
                  : EmptyState(
                      icon: Icons.cloud_off_outlined,
                      title: "Can't load your recipes",
                      message: _error!,
                      action: OutlinedButton(onPressed: _load, child: const Text('Try again')),
                    ),
            )
          : RefreshIndicator(
              onRefresh: _load,
              child: QuickScroll(
                builder: (controller) => CustomScrollView(
                controller: controller,
                slivers: [
                  if (others.isNotEmpty && shown.isNotEmpty)
                    SliverToBoxAdapter(
                      child: SingleChildScrollView(
                        scrollDirection: Axis.horizontal,
                        padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
                        child: Row(
                          children: [
                            for (final (id, count) in others)
                              Padding(
                                padding: const EdgeInsets.only(right: 8),
                                child: PicturePill(
                                  key: ValueKey('pill-$id'),
                                  picture: _byDish ? dietPicture(id) : categoryPicture(id),
                                  label: _byDish ? dietNames[id]! : categoryNames[id]!,
                                  count: count,
                                  selected: id == within,
                                  onTap: () => setState(() => _within = id == within ? null : id),
                                ),
                              ),
                          ],
                        ),
                      ),
                    ),
                  if (shown.isNotEmpty && dietWarnings[widget.diet] != null)
                    SliverToBoxAdapter(
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(20, 2, 20, 14),
                        child: Text(dietWarnings[widget.diet]!, style: theme.textTheme.bodySmall),
                      ),
                    ),
                  if (shown.isEmpty)
                    SliverFillRemaining(
                      hasScrollBody: false,
                      child: EmptyState(
                        icon: Icons.restaurant_menu_outlined,
                        title: 'Nothing here yet',
                        message: _byDish
                            ? 'Recipes come here by themselves when they are $name.'
                            : 'Recipes come here by themselves. What fits: ${dietMeanings[widget.diet]}',
                      ),
                    )
                  else
                    RecipeGrid(
                      recipes: shown,
                      onTap: (recipe) => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: recipe.id))),
                      bottomPadding: 32,
                    ),
                ],
              ),
              ),
            ),
    );
  }
}
