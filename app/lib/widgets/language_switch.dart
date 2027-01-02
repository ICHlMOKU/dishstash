import 'package:material_ui/material_ui.dart';

import 'translate_sheet.dart';

/// Above a recipe's ingredients, steps and notes, on every recipe: as it was written, in your language, or in any other.
class LanguageSwitch extends StatelessWidget {
  const LanguageSwitch({
    super.key,
    required this.written,
    required this.other,
    required this.showing,
    required this.working,
    required this.onPick,
    required this.onMore,
  });

  /// The language it was written in, or empty when nobody knows for sure.
  final String written;

  /// The language offered beside it, or null when it's in yours already.
  final String? other;

  /// What is shown now, or null for the recipe as it was written.
  final String? showing;

  /// The AI is busy translating.
  final bool working;

  /// A language, or null for the recipe as it was written.
  final ValueChanged<String?> onPick;
  final VoidCallback onMore;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final other = this.other, name = recipeLanguages[other] ?? '';
    final now = working ? other : showing;
    Widget choice(String label, VoidCallback onTap, {bool on = false, bool link = false}) => Semantics(
          button: true,
          selected: on,
          child: InkWell(
            borderRadius: BorderRadius.circular(10),
            onTap: working || on ? null : onTap,
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 11),
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.titleSmall?.copyWith(color: on ? scheme.onSurface : link ? scheme.tertiary : scheme.onSurfaceVariant),
              ),
            ),
          ),
        );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          key: const ValueKey('language-switch'),
          children: [
            Icon(Icons.translate_rounded, size: 18, color: scheme.onSurfaceVariant),
            Flexible(child: choice(recipeLanguages[written] ?? 'Original', () => onPick(null), on: now == null)),
            if (other != null) Flexible(child: choice(name, () => onPick(other), on: now == other)),
            choice(other == null ? 'Any language' : 'More', onMore, link: true),
          ],
        ),
        if (working) ...[
          const SizedBox(height: 10),
          const LinearProgressIndicator(),
          const SizedBox(height: 6),
          Text('Translating into $name. You can keep reading.', style: theme.textTheme.bodySmall),
        ] else if (showing != null)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text('Translated by AI. The recipe itself stays as it was written.', style: theme.textTheme.bodySmall),
          ),
        SizedBox(height: working || showing != null ? 14 : 6),
      ],
    );
  }
}
