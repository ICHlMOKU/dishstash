import 'package:material_ui/material_ui.dart';

import 'translate_sheet.dart';

/// Above a recipe's ingredients and steps: as it was written, or in your language. A third button has all the others.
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

  /// The language it can be read in instead.
  final String other;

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
    final name = recipeLanguages[other]!;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: SegmentedButton<String>(
                key: const ValueKey('language-switch'),
                showSelectedIcon: false,
                segments: [
                  ButtonSegment(value: '', label: Text(recipeLanguages[written] ?? 'Original', overflow: TextOverflow.ellipsis)),
                  ButtonSegment(value: other, label: Text(name, overflow: TextOverflow.ellipsis)),
                ],
                selected: {working ? other : showing ?? ''},
                onSelectionChanged: working ? null : (picked) => onPick(picked.first.isEmpty ? null : picked.first),
              ),
            ),
            const SizedBox(width: 8),
            IconButton.filledTonal(
              key: const ValueKey('other-languages'),
              tooltip: 'Another language',
              onPressed: working ? null : onMore,
              icon: const Icon(Icons.translate_rounded),
            ),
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
        const SizedBox(height: 16),
      ],
    );
  }
}
