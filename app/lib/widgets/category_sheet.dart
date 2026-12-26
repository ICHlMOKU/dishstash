import 'package:material_ui/material_ui.dart';

import '../util/categories.dart';
import 'common.dart';

/// Picks the kind of dish a recipe is. Comes back with the category, '' to let Dishstash work it out again, or null.
Future<String?> pickCategory(BuildContext context, {required String current, required bool picked}) {
  return openSheet<String>(context, (sheet) {
    final theme = Theme.of(sheet);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Category', style: theme.textTheme.headlineSmall),
            const SizedBox(height: 4),
            Text(
              picked ? 'You picked this one.' : 'Dishstash picked this one by itself. Tap another if it got it wrong.',
              style: theme.textTheme.bodySmall,
            ),
            const SizedBox(height: 14),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final MapEntry(key: category, value: name) in categoryNames.entries)
                  CategoryPill(
                    category: category,
                    label: name,
                    selected: category == current,
                    onTap: () => Navigator.pop(sheet, category),
                  ),
              ],
            ),
            if (picked) ...[
              const SizedBox(height: 12),
              TextButton.icon(
                onPressed: () => Navigator.pop(sheet, ''),
                icon: const Icon(Icons.auto_awesome_outlined),
                label: const Text('Let Dishstash pick'),
              ),
            ],
          ],
        ),
      ),
    );
  });
}

/// A category as a pill: its picture, its name and, in the list of recipes, how many there are.
class CategoryPill extends StatelessWidget {
  const CategoryPill({super.key, required this.category, required this.label, required this.selected, required this.onTap, this.count});

  final String category;
  final String label;
  final bool selected;
  final VoidCallback onTap;
  final int? count;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final ink = selected ? scheme.surface : scheme.onSurface;
    return Semantics(
      button: true,
      selected: selected,
      child: Material(
        color: selected ? scheme.onSurface : scheme.surfaceContainerLow,
        shape: const StadiumBorder(),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(10, 7, 14, 7),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Image.asset(categoryPicture(category), width: 28, height: 28, excludeFromSemantics: true),
                const SizedBox(width: 8),
                Text(label, style: theme.textTheme.titleSmall?.copyWith(color: ink)),
                if (count != null) ...[
                  const SizedBox(width: 7),
                  Text('$count', style: theme.textTheme.bodySmall?.copyWith(color: ink.withValues(alpha: 0.7), fontWeight: FontWeight.w700)),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
