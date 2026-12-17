import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/format.dart';
import '../util/ingredients.dart';
import '../widgets/common.dart';
import 'cook_screen.dart';
import 'recipe_actions.dart';
import 'video_screen.dart';

/// One recipe: photo, ingredients you can scale and pick, method, nutrition and notes.
class RecipeScreen extends StatefulWidget {
  const RecipeScreen({super.key, required this.recipeId});

  final int recipeId;

  @override
  State<RecipeScreen> createState() => _RecipeScreenState();
}

class _RecipeScreenState extends State<RecipeScreen> {
  Recipe? _recipe;
  String? _error;
  int? _servings;
  double _multiplier = 1;
  final Set<int> _picked = {};

  static const _multipliers = [0.5, 1.0, 1.5, 2.0, 3.0, 4.0];

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await AppScope.read(context).api.get('/api/recipes/${widget.recipeId}');
      if (!mounted) return;
      final recipe = Recipe.fromJson(Map<String, dynamic>.from(data as Map));
      setState(() {
        _recipe = recipe;
        _servings ??= recipe.servings;
        _error = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString());
    }
  }

  double get _factor {
    final recipe = _recipe;
    if (recipe == null) return 1;
    if (recipe.servings != null && recipe.servings! > 0 && _servings != null) return _servings! / recipe.servings!;
    return _multiplier;
  }

  void _changeAmount(int direction) {
    final recipe = _recipe;
    if (recipe == null) return;
    setState(() {
      if (recipe.servings != null && _servings != null) {
        final next = _servings! + direction;
        _servings = next < 1 ? 1 : (next > 99 ? 99 : next);
      } else {
        final index = _multipliers.indexOf(_multiplier) + direction;
        final next = index < 0 ? 0 : (index >= _multipliers.length ? _multipliers.length - 1 : index);
        _multiplier = _multipliers[next];
      }
    });
  }

  void _replace(Recipe recipe) {
    setState(() => _recipe = recipe);
    AppScope.read(context).recipesChanged();
  }

  @override
  Widget build(BuildContext context) {
    final recipe = _recipe;
    if (recipe == null) {
      return Scaffold(
        appBar: AppBar(),
        body: Center(
          child: _error == null
              ? const CircularProgressIndicator()
              : EmptyState(
                  icon: Icons.cloud_off_outlined,
                  title: "Can't open this recipe",
                  message: _error!,
                  action: OutlinedButton(onPressed: _load, child: const Text('Try again')),
                ),
        ),
      );
    }
    final theme = Theme.of(context);
    final state = AppScope.of(context);
    final actions = RecipeActions(context: context, recipe: recipe, onChanged: _replace, onReload: _load);
    return Scaffold(
      body: CustomScrollView(
        slivers: [
          SliverAppBar(
            expandedHeight: recipe.image == null ? 140 : 360,
            pinned: true,
            stretch: true,
            backgroundColor: theme.colorScheme.surface,
            leading: const _RoundButton(child: BackButton()),
            actions: [
              _RoundButton(child: IconButton(tooltip: 'Share', icon: const Icon(Icons.ios_share), onPressed: actions.share)),
              _RoundButton(child: actions.moreMenu()),
              const SizedBox(width: 8),
            ],
            flexibleSpace: FlexibleSpaceBar(
              background: recipe.video == null
                  ? (recipe.image == null ? Container(color: theme.colorScheme.primaryContainer) : NetImage(recipe.image))
                  : _VideoCover(
                      image: recipe.image,
                      onPlay: () => Navigator.of(context).push(MaterialPageRoute(
                        builder: (_) => VideoScreen(url: state.api.imageUrl(recipe.video)),
                      )),
                    ),
            ),
          ),
          SliverToBoxAdapter(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 20, 20, 0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _SourceLine(recipe: recipe),
                  const SizedBox(height: 10),
                  Text(recipe.title, style: theme.textTheme.headlineMedium),
                  if (recipe.description.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Text(recipe.description, style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
                  ],
                  const SizedBox(height: 16),
                  _Facts(recipe: recipe),
                  const SizedBox(height: 20),
                  FilledButton.icon(
                    onPressed: recipe.steps.isEmpty && recipe.ingredients.isEmpty
                        ? null
                        : () => Navigator.of(context).push(MaterialPageRoute<void>(
                              builder: (_) => CookScreen(recipe: recipe, factor: _factor),
                            )),
                    style: FilledButton.styleFrom(
                      minimumSize: const Size.fromHeight(54),
                      backgroundColor: Palette.saffron,
                      foregroundColor: Palette.onSaffron,
                      textStyle: theme.textTheme.labelLarge?.copyWith(fontSize: 17, fontWeight: FontWeight.w700),
                    ),
                    icon: const Icon(Icons.local_fire_department_outlined),
                    label: const Text('Start cooking'),
                  ),
                  const SizedBox(height: 14),
                  Row(
                    children: [
                      Expanded(
                        child: _ActionTile(
                          icon: Icons.shopping_basket_outlined,
                          label: _picked.isEmpty ? 'Groceries' : 'Add ${_picked.length}',
                          onTap: () => actions.addToGroceries(_factor, _picked.isEmpty ? null : (_picked.toList()..sort())),
                        ),
                      ),
                      Expanded(child: _ActionTile(icon: Icons.calendar_month_outlined, label: 'Plan', onTap: actions.addToPlan)),
                      Expanded(child: _ActionTile(icon: Icons.folder_outlined, label: 'Folder', onTap: actions.chooseFolders)),
                      if (state.aiEnabled)
                        Expanded(child: _ActionTile(icon: Icons.savings_outlined, label: 'Cheaper', onTap: actions.makeCheaper)),
                    ],
                  ),
                  const SizedBox(height: 28),
                  _IngredientsHeader(
                    servings: _servings,
                    multiplier: _multiplier,
                    hasServings: recipe.servings != null,
                    onChange: _changeAmount,
                  ),
                  if (recipe.ingredients.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 2, bottom: 6),
                      child: Text(
                        _picked.isEmpty ? 'Tap items to pick only some for your grocery list.' : '${_picked.length} picked for your grocery list.',
                        style: theme.textTheme.bodySmall,
                      ),
                    ),
                  ..._ingredientRows(recipe, theme),
                  const SizedBox(height: 28),
                  if (recipe.steps.isNotEmpty) ...[
                    Text('Method', style: theme.textTheme.titleLarge),
                    const SizedBox(height: 12),
                    ..._stepRows(recipe, theme),
                  ],
                  if (recipe.nutrition.isNotEmpty) ...[
                    const SizedBox(height: 16),
                    Text('Nutrition', style: theme.textTheme.titleLarge),
                    const SizedBox(height: 4),
                    Text('Per serving, from the original recipe', style: theme.textTheme.bodySmall),
                    const SizedBox(height: 12),
                    _NutritionGrid(nutrition: recipe.nutrition),
                  ],
                  if (recipe.notes.isNotEmpty) ...[
                    const SizedBox(height: 28),
                    Text('Notes', style: theme.textTheme.titleLarge),
                    const SizedBox(height: 8),
                    Text(recipe.notes, style: theme.textTheme.bodyMedium),
                  ],
                  if (recipe.folders.isNotEmpty) ...[
                    const SizedBox(height: 28),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        for (final folder in recipe.folders)
                          Chip(
                            avatar: const Icon(Icons.folder_outlined, size: 18),
                            label: Text(folder.name),
                            side: BorderSide.none,
                            backgroundColor: theme.colorScheme.surfaceContainerLow,
                          ),
                      ],
                    ),
                  ],
                  if (!recipe.canEdit) ...[
                    const SizedBox(height: 20),
                    Text('Saved by ${recipe.ownerName}', style: theme.textTheme.bodySmall),
                  ],
                  const SizedBox(height: 48),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  List<Widget> _ingredientRows(Recipe recipe, ThemeData theme) {
    final rows = <Widget>[];
    String? group;
    for (var i = 0; i < recipe.ingredients.length; i++) {
      final item = recipe.ingredients[i];
      if (item.group != group) {
        group = item.group;
        if (group != null && group.isNotEmpty) {
          rows.add(Padding(
            padding: const EdgeInsets.only(top: 14, bottom: 4),
            child: Text(group, style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
          ));
        }
      }
      final picked = _picked.contains(i);
      rows.add(InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () => setState(() => picked ? _picked.remove(i) : _picked.add(i)),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 11),
          decoration: BoxDecoration(border: Border(bottom: BorderSide(color: theme.colorScheme.outlineVariant))),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              AnimatedContainer(
                duration: const Duration(milliseconds: 150),
                width: 22,
                height: 22,
                margin: const EdgeInsets.only(top: 1, right: 14),
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: picked ? Palette.saffron : Colors.transparent,
                  border: Border.all(color: picked ? Palette.saffron : theme.colorScheme.outline, width: 2),
                ),
                child: picked ? const Icon(Icons.check, size: 15, color: Palette.onSaffron) : null,
              ),
              Expanded(child: Text(scaleIngredient(item.text, _factor), style: theme.textTheme.bodyLarge)),
            ],
          ),
        ),
      ));
    }
    return rows;
  }

  List<Widget> _stepRows(Recipe recipe, ThemeData theme) {
    final rows = <Widget>[];
    for (var i = 0; i < recipe.steps.length; i++) {
      rows.add(Padding(
        padding: const EdgeInsets.only(bottom: 18),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 30,
              height: 30,
              margin: const EdgeInsets.only(right: 14),
              alignment: Alignment.center,
              decoration: BoxDecoration(color: theme.colorScheme.primaryContainer, shape: BoxShape.circle),
              child: Text('${i + 1}', style: TextStyle(fontFamily: titleFont, fontSize: 15, color: theme.colorScheme.onPrimaryContainer)),
            ),
            Expanded(child: Text(recipe.steps[i].text, style: theme.textTheme.bodyLarge)),
          ],
        ),
      ));
    }
    return rows;
  }
}

/// The recipe's photo with a play button: the saved video opens full screen.
class _VideoCover extends StatelessWidget {
  const _VideoCover({required this.image, required this.onPlay});

  final String? image;
  final VoidCallback onPlay;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onPlay,
      child: Stack(
        fit: StackFit.expand,
        children: [
          image == null ? Container(color: Theme.of(context).colorScheme.primaryContainer) : NetImage(image),
          Center(
            child: Semantics(
              button: true,
              label: 'Play video',
              child: Container(
                padding: const EdgeInsets.all(14),
                decoration: const BoxDecoration(color: Colors.black54, shape: BoxShape.circle),
                child: const Icon(Icons.play_arrow, color: Colors.white, size: 44),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _RoundButton extends StatelessWidget {
  const _RoundButton({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(4),
      child: DecoratedBox(
        decoration: BoxDecoration(color: Theme.of(context).colorScheme.surface.withValues(alpha: 0.88), shape: BoxShape.circle),
        child: child,
      ),
    );
  }
}

class _SourceLine extends StatelessWidget {
  const _SourceLine({required this.recipe});

  final Recipe recipe;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final parts = [
      sourceName(recipe.sourceKind),
      if (recipe.author.isNotEmpty) (recipe.sourceKind == 'instagram' || recipe.sourceKind == 'tiktok') ? '@${recipe.author}' : recipe.author,
    ];
    final row = Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(sourceIcon(recipe.sourceKind), size: 16, color: theme.colorScheme.onSurfaceVariant),
        const SizedBox(width: 6),
        Flexible(
          child: Text(parts.join('  ·  '), maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodySmall),
        ),
        if (recipe.sourceUrl.isNotEmpty) ...[
          const SizedBox(width: 4),
          Icon(Icons.open_in_new, size: 14, color: theme.colorScheme.onSurfaceVariant),
        ],
      ],
    );
    if (recipe.sourceUrl.isEmpty) return row;
    return InkWell(onTap: () => Native.openUrl(recipe.sourceUrl), child: Padding(padding: const EdgeInsets.symmetric(vertical: 4), child: row));
  }
}

class _Facts extends StatelessWidget {
  const _Facts({required this.recipe});

  final Recipe recipe;

  @override
  Widget build(BuildContext context) {
    final facts = <(String, String)>[
      if (recipe.prepMinutes != null) ('Prep', minutesText(recipe.prepMinutes)),
      if (recipe.cookMinutes != null) ('Cook', minutesText(recipe.cookMinutes)),
      if (recipe.totalMinutes != null) ('Total', minutesText(recipe.totalMinutes)),
      if (recipe.servings != null) ('Serves', '${recipe.servings}') else if (recipe.yieldsText.isNotEmpty) ('Makes', recipe.yieldsText),
    ];
    if (facts.isEmpty) return const SizedBox.shrink();
    final theme = Theme.of(context);
    return Wrap(
      spacing: 10,
      runSpacing: 10,
      children: [
        for (final (label, value) in facts)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
            decoration: BoxDecoration(color: theme.colorScheme.surfaceContainerLow, borderRadius: BorderRadius.circular(14)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: theme.textTheme.bodySmall),
                Text(value, style: theme.textTheme.titleMedium),
              ],
            ),
          ),
      ],
    );
  }
}

class _ActionTile extends StatelessWidget {
  const _ActionTile({required this.icon, required this.label, required this.onTap});

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 6),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 52,
              height: 52,
              decoration: BoxDecoration(color: theme.colorScheme.surfaceContainerLow, shape: BoxShape.circle),
              child: Icon(icon),
            ),
            const SizedBox(height: 6),
            Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              textAlign: TextAlign.center,
              style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurface),
            ),
          ],
        ),
      ),
    );
  }
}

class _IngredientsHeader extends StatelessWidget {
  const _IngredientsHeader({required this.servings, required this.multiplier, required this.hasServings, required this.onChange});

  final int? servings;
  final double multiplier;
  final bool hasServings;
  final void Function(int) onChange;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final label = hasServings && servings != null
        ? '$servings serving${servings == 1 ? '' : 's'}'
        : '${formatAmount(multiplier, null)}×';
    return Row(
      children: [
        Expanded(child: Text('Ingredients', style: theme.textTheme.titleLarge)),
        Container(
          decoration: BoxDecoration(color: theme.colorScheme.surfaceContainerLow, borderRadius: BorderRadius.circular(24)),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              IconButton(visualDensity: VisualDensity.compact, tooltip: 'Fewer', onPressed: () => onChange(-1), icon: const Icon(Icons.remove)),
              Text(label, style: theme.textTheme.titleMedium),
              IconButton(visualDensity: VisualDensity.compact, tooltip: 'More', onPressed: () => onChange(1), icon: const Icon(Icons.add)),
            ],
          ),
        ),
      ],
    );
  }
}

class _NutritionGrid extends StatelessWidget {
  const _NutritionGrid({required this.nutrition});

  final Map<String, String> nutrition;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Wrap(
      spacing: 10,
      runSpacing: 10,
      children: [
        for (final entry in nutrition.entries)
          Container(
            constraints: const BoxConstraints(minWidth: 100),
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            decoration: BoxDecoration(color: theme.colorScheme.surfaceContainerLow, borderRadius: BorderRadius.circular(14)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(entry.key, style: theme.textTheme.bodySmall),
                Text(entry.value, style: theme.textTheme.titleMedium),
              ],
            ),
          ),
      ],
    );
  }
}
