import 'package:material_ui/material_ui.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../state/app_state.dart';
import 'common.dart';

/// The languages a recipe can be read in, each in its own words.
const recipeLanguages = {
  'en': 'English', 'fa': 'فارسی', 'ar': 'العربية', 'tr': 'Türkçe', 'es': 'Español', 'fr': 'Français', 'de': 'Deutsch',
  'it': 'Italiano', 'pt': 'Português', 'nl': 'Nederlands', 'ru': 'Русский', 'hi': 'हिन्दी', 'ur': 'اردو', 'zh': '中文',
  'ja': '日本語', 'ko': '한국어', 'vi': 'Tiếng Việt', 'id': 'Bahasa Indonesia',
};

/// Which language a recipe is written in, for its voice and for what to offer: what the server says, or else "fa", "ar", or
/// "en" for anything in Latin letters.
String languageOf(Recipe recipe) {
  if (recipeLanguages.containsKey(recipe.language)) return recipe.language;
  final text = [recipe.title, ...recipe.steps.map((s) => s.text), ...recipe.ingredients.map((i) => i.text)].join(' ');
  final eastern = RegExp('[\u0600-\u06FF]').allMatches(text).length;
  if (eastern * 2 < RegExp('[A-Za-z\u0600-\u06FF]').allMatches(text).length) return 'en';
  return RegExp('[پچژگکی]').hasMatch(text) ? 'fa' : 'ar';
}

/// The recipe's words in [language]: the ones that came with it, or new ones by the AI.
Future<Map<String, dynamic>> translated(Api api, Recipe recipe, String language) async {
  if (recipe.told[language] case final told?) return told;
  // an AI on a small home server can take minutes over a long recipe
  return Map<String, dynamic>.from(await api.post('/api/recipes/${recipe.id}/translate', {'language': language}, const Duration(minutes: 4)) as Map);
}

/// Picks a language and comes back with the translation, "" for the original, or null when closed.
/// The result is (language, translation).
Future<(String, Map<String, dynamic>?)?> pickTranslation(BuildContext context, Recipe recipe, String? showing) {
  return openSheet<(String, Map<String, dynamic>?)>(context, (_) => _TranslateSheet(recipe: recipe, showing: showing));
}

class _TranslateSheet extends StatefulWidget {
  const _TranslateSheet({required this.recipe, required this.showing});

  final Recipe recipe;
  final String? showing;

  @override
  State<_TranslateSheet> createState() => _TranslateSheetState();
}

class _TranslateSheetState extends State<_TranslateSheet> {
  String? _working;
  String? _error;

  Future<void> _pick(String language) async {
    if (_working != null) return;
    setState(() {
      _working = language;
      _error = null;
    });
    try {
      final told = await translated(AppScope.read(context).api, widget.recipe, language);
      if (mounted) Navigator.pop(context, (language, told));
    } catch (e) {
      if (mounted) {
        setState(() {
          _working = null;
          _error = '$e';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final ai = AppScope.of(context).aiEnabled;
    final written = languageOf(widget.recipe);
    final ready = widget.recipe.translations;
    final codes = recipeLanguages.keys.where((code) => (code != written || widget.recipe.language.isEmpty && written == 'en') && (ai || ready.contains(code))).toList()
      // the ones already made first: they open at once
      ..sort((a, b) => (ready.contains(a) ? 0 : 1).compareTo(ready.contains(b) ? 0 : 1));
    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.75),
        child: ListView(
          shrinkWrap: true,
          padding: const EdgeInsets.only(bottom: 16),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 4),
              child: Text('Read it in', style: theme.textTheme.headlineSmall),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Text(
                _error ?? (_working == null ? 'Your recipe stays as it is. The translation is kept beside it.' : 'Translating into ${recipeLanguages[_working]}…'),
                style: theme.textTheme.bodySmall?.copyWith(color: _error == null ? null : theme.colorScheme.error),
              ),
            ),
            if (_working != null) const LinearProgressIndicator(),
            if (widget.showing != null)
              SheetOption(icon: Icons.undo_rounded, label: 'The original', onTap: () => Navigator.pop(context, ('', null))),
            for (final code in codes)
              SheetOption(
                icon: code == widget.showing ? Icons.check_circle : (ready.contains(code) ? Icons.done_rounded : Icons.translate_rounded),
                label: recipeLanguages[code]!,
                detail: ready.contains(code) ? 'Already translated' : null,
                onTap: () => _pick(code),
              ),
          ],
        ),
      ),
    );
  }
}
