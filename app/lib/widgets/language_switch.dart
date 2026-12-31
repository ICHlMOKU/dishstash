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

  static const _more = '+';

  static Widget _label(String text) => Text(text, maxLines: 1, overflow: TextOverflow.ellipsis);

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final other = this.other, name = recipeLanguages[other] ?? '';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: double.infinity,
          child: SegmentedButton<String>(
            key: const ValueKey('language-switch'),
            showSelectedIcon: false,
            segments: [
              ButtonSegment(value: '', label: _label(recipeLanguages[written] ?? 'Original')),
              if (other != null) ButtonSegment(value: other, label: _label(name)),
              ButtonSegment(
                value: _more,
                icon: const Icon(Icons.translate_rounded, size: 18),
                label: _label(other == null ? 'Any language' : 'More'),
                tooltip: 'Read it in any language',
              ),
            ],
            selected: {working ? other! : showing ?? ''},
            onSelectionChanged: working
                ? null
                : (picked) => switch (picked.first) {
                      _more => onMore(),
                      '' => onPick(null),
                      final language => onPick(language),
                    },
          ),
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
