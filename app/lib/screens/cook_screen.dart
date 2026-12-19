import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/step_amounts.dart';
import '../util/units.dart';
import '../widgets/common.dart';

/// Cooking mode: one step at a time in large type, the screen stays on, ingredients a tap away.
class CookScreen extends StatefulWidget {
  const CookScreen({super.key, required this.recipe, required this.factor});

  final Recipe recipe;
  final double factor;

  @override
  State<CookScreen> createState() => _CookScreenState();
}

class _CookScreenState extends State<CookScreen> {
  final _pages = PageController();
  final Set<int> _done = {};
  int _page = 0;

  // the first page lists the ingredients, then one page per step
  int get _pageCount => widget.recipe.steps.length + 1;

  @override
  void initState() {
    super.initState();
    Native.keepScreenOn(true);
  }

  @override
  void dispose() {
    Native.keepScreenOn(false);
    _pages.dispose();
    super.dispose();
  }

  void _go(int page) {
    _pages.animateToPage(page, duration: const Duration(milliseconds: 280), curve: Curves.easeOutCubic);
  }

  void _showIngredients() {
    openSheet<void>(context, (sheet) => StatefulBuilder(
          builder: (sheet, setSheet) => SafeArea(
            child: ConstrainedBox(
              constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheet).height * 0.8),
              child: ListView(
                shrinkWrap: true,
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
                children: [
                  Text('Ingredients', style: Theme.of(sheet).textTheme.headlineSmall),
                  const SizedBox(height: 8),
                  ..._ingredientTiles(sheet, () => setSheet(() {})),
                ],
              ),
            ),
          ),
        ));
  }

  /// What each ingredient line weighs, when the nutrition estimate worked it out.
  Map<String, double> get _weights => {
        for (final item in widget.recipe.nutritionEstimate?.items ?? const <NutritionItem>[]) item.text: item.grams,
      };

  List<Widget> _ingredientTiles(BuildContext context, VoidCallback refresh) {
    final theme = Theme.of(context);
    final units = AppScope.of(context).units;
    final tiles = <Widget>[];
    String? group;
    final items = widget.recipe.ingredients;
    for (var i = 0; i < items.length; i++) {
      if (items[i].group != group) {
        group = items[i].group;
        if (group != null && group.isNotEmpty) {
          tiles.add(Padding(
            padding: const EdgeInsets.only(top: 14, bottom: 2),
            child: Text(group, style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
          ));
        }
      }
      final done = _done.contains(i);
      tiles.add(InkWell(
        onTap: () {
          setState(() => done ? _done.remove(i) : _done.add(i));
          refresh();
        },
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 10),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(done ? Icons.check_circle : Icons.radio_button_unchecked, color: done ? Palette.pistachio : theme.colorScheme.outline),
              const SizedBox(width: 14),
              Expanded(
                child: Text(
                  showIngredient(
                    items[i].text,
                    factor: widget.factor,
                    units: units,
                    grams: _weights[items[i].text],
                  ),
                  style: theme.textTheme.bodyLarge?.copyWith(
                    fontSize: 19,
                    decoration: done ? TextDecoration.lineThrough : null,
                    color: done ? theme.colorScheme.onSurfaceVariant : null,
                  ),
                ),
              ),
            ],
          ),
        ),
      ));
    }
    return tiles;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final units = AppScope.of(context).units;
    final steps = widget.recipe.steps;
    final last = _page == _pageCount - 1;
    return Scaffold(
      appBar: AppBar(
        backgroundColor: theme.colorScheme.surface,
        title: Text(
          _page == 0 ? 'Get ready' : 'Step $_page of ${steps.length}',
          style: theme.textTheme.titleMedium,
        ),
        actions: [
          if (widget.recipe.ingredients.isNotEmpty)
            TextButton.icon(onPressed: _showIngredients, icon: const Icon(Icons.list_alt), label: const Text('Ingredients')),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            LinearProgressIndicator(
              value: (_page + 1) / _pageCount,
              backgroundColor: theme.colorScheme.surfaceContainerLow,
              color: Palette.saffron,
              minHeight: 4,
            ),
            Expanded(
              child: PageView.builder(
                controller: _pages,
                itemCount: _pageCount,
                onPageChanged: (page) => setState(() => _page = page),
                itemBuilder: (context, index) {
                  if (index == 0) {
                    return ListView(
                      padding: const EdgeInsets.fromLTRB(24, 24, 24, 24),
                      children: [
                        Text(widget.recipe.title, style: theme.textTheme.headlineMedium),
                        const SizedBox(height: 8),
                        Text('Gather these first. Tap each one as you get it out.', style: theme.textTheme.bodyMedium),
                        const SizedBox(height: 12),
                        ..._ingredientTiles(context, () {}),
                      ],
                    );
                  }
                  return SingleChildScrollView(
                    padding: const EdgeInsets.fromLTRB(28, 36, 28, 28),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('$index', style: const TextStyle(fontFamily: titleFont, fontWeight: FontWeight.w800, fontSize: 64, height: 1, color: Palette.saffron)),
                        const SizedBox(height: 20),
                        Text(showStep(steps[index - 1].text, factor: widget.factor, units: units), style: theme.textTheme.bodyLarge?.copyWith(fontSize: 26, height: 1.45)),
                      ],
                    ),
                  );
                },
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 16),
              child: Row(
                children: [
                  if (_page > 0)
                    Expanded(
                      child: OutlinedButton(
                        style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(56)),
                        onPressed: () => _go(_page - 1),
                        child: const Text('Back'),
                      ),
                    ),
                  if (_page > 0) const SizedBox(width: 12),
                  Expanded(
                    flex: 2,
                    child: FilledButton(
                      style: FilledButton.styleFrom(
                        minimumSize: const Size.fromHeight(56),
                        backgroundColor: Palette.saffron,
                        foregroundColor: Palette.onSaffron,
                        textStyle: theme.textTheme.labelLarge?.copyWith(fontSize: 17, fontWeight: FontWeight.w700),
                      ),
                      onPressed: last ? () => Navigator.of(context).pop() : () => _go(_page + 1),
                      child: Text(last ? 'Done' : (_page == 0 ? 'Start' : 'Next step')),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
