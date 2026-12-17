import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/common.dart';
import 'recipe_screen.dart';

/// Write a recipe, or change one you saved. Ingredients and steps are one per line;
/// a line ending in ":" (like "Sauce:") starts a group.
class RecipeEditScreen extends StatefulWidget {
  const RecipeEditScreen({super.key, this.recipe, this.folderId});

  final Recipe? recipe;
  final int? folderId;

  @override
  State<RecipeEditScreen> createState() => _RecipeEditScreenState();
}

class _RecipeEditScreenState extends State<RecipeEditScreen> {
  late final TextEditingController _title;
  late final TextEditingController _description;
  late final TextEditingController _servings;
  late final TextEditingController _prep;
  late final TextEditingController _cook;
  late final TextEditingController _ingredients;
  late final TextEditingController _steps;
  late final TextEditingController _notes;
  late final TextEditingController _source;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    final r = widget.recipe;
    _title = TextEditingController(text: r?.title ?? '');
    _description = TextEditingController(text: r?.description ?? '');
    _servings = TextEditingController(text: r?.servings?.toString() ?? '');
    _prep = TextEditingController(text: r?.prepMinutes?.toString() ?? '');
    _cook = TextEditingController(text: r?.cookMinutes?.toString() ?? '');
    _ingredients = TextEditingController(text: r == null ? '' : _linesToText(r.ingredients));
    _steps = TextEditingController(text: r == null ? '' : _linesToText(r.steps));
    _notes = TextEditingController(text: r?.notes ?? '');
    _source = TextEditingController(text: r?.sourceUrl ?? '');
  }

  @override
  void dispose() {
    for (final c in [_title, _description, _servings, _prep, _cook, _ingredients, _steps, _notes, _source]) {
      c.dispose();
    }
    super.dispose();
  }

  static String _linesToText(List<Line> lines) {
    final out = <String>[];
    String? group;
    for (final line in lines) {
      if (line.group != group) {
        group = line.group;
        if (group != null && group.isNotEmpty) {
          if (out.isNotEmpty) out.add('');
          out.add('$group:');
        }
      }
      out.add(line.text);
    }
    return out.join('\n');
  }

  static List<Map<String, dynamic>> _textToLines(String text) {
    final out = <Map<String, dynamic>>[];
    String? group;
    for (final raw in text.split('\n')) {
      final line = raw.trim();
      if (line.isEmpty) continue;
      final isHeading = line.endsWith(':') && line.length <= 41 && !RegExp(r'^\d').hasMatch(line);
      if (isHeading) {
        group = line.substring(0, line.length - 1).trim();
        continue;
      }
      out.add({'text': line.replaceFirst(RegExp(r'^(?:[-•*]|\d{1,2}[.)])\s+'), ''), 'group': group});
    }
    return out;
  }

  Future<void> _save() async {
    if (_title.text.trim().isEmpty) {
      showMessage(context, 'Give the recipe a name.');
      return;
    }
    final state = AppScope.read(context);
    setState(() => _saving = true);
    final body = {
      'title': _title.text.trim(),
      'description': _description.text.trim(),
      'servings': int.tryParse(_servings.text.trim()),
      'prep_minutes': int.tryParse(_prep.text.trim()),
      'cook_minutes': int.tryParse(_cook.text.trim()),
      'ingredients': _textToLines(_ingredients.text),
      'steps': _textToLines(_steps.text),
      'notes': _notes.text.trim(),
      'source_url': _source.text.trim(),
    };
    try {
      if (widget.recipe == null) {
        final data = await state.api.post('/api/recipes', {...body, 'folder_id': widget.folderId}) as Map;
        state.recipesChanged();
        if (!mounted) return;
        await Navigator.of(context).pushReplacement(
          MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: (data['id'] as num).toInt())),
        );
      } else {
        // total time follows prep + cook; a recipe that only ever had a total keeps it
        final keepTotal = body['prep_minutes'] == null && body['cook_minutes'] == null;
        await state.api.put('/api/recipes/${widget.recipe!.id}', {
          ...body,
          'total_minutes': keepTotal ? widget.recipe!.totalMinutes : null,
        });
        if (!mounted) return;
        Navigator.of(context).pop(true);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      showError(context, e);
    }
  }

  Widget _field(TextEditingController controller, String label,
      {String? hint, int maxLines = 1, TextInputType? keyboard, TextCapitalization caps = TextCapitalization.sentences}) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: TextField(
        controller: controller,
        minLines: maxLines > 1 ? 3 : 1,
        maxLines: maxLines,
        keyboardType: keyboard ?? (maxLines > 1 ? TextInputType.multiline : TextInputType.text),
        textCapitalization: caps,
        decoration: fieldDecoration(context, label: label, hint: hint),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.recipe == null ? 'New recipe' : 'Edit recipe', style: theme.textTheme.titleLarge),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: FilledButton(
              onPressed: _saving ? null : _save,
              style: FilledButton.styleFrom(backgroundColor: Palette.saffron, foregroundColor: Palette.onSaffron),
              child: Text(_saving ? 'Saving…' : 'Save'),
            ),
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 40),
          children: [
            _field(_title, 'Name', caps: TextCapitalization.words),
            _field(_description, 'Short description', maxLines: 4),
            Row(
              children: [
                Expanded(child: _field(_servings, 'Serves', keyboard: TextInputType.number)),
                const SizedBox(width: 10),
                Expanded(child: _field(_prep, 'Prep (min)', keyboard: TextInputType.number)),
                const SizedBox(width: 10),
                Expanded(child: _field(_cook, 'Cook (min)', keyboard: TextInputType.number)),
              ],
            ),
            Text('Ingredients', style: theme.textTheme.titleMedium),
            const SizedBox(height: 4),
            Text('One per line. Start a group with a line like "Sauce:".', style: theme.textTheme.bodySmall),
            const SizedBox(height: 8),
            _field(_ingredients, 'Ingredients', hint: '2 cups basmati rice\n1 tsp salt', maxLines: 18),
            Text('Method', style: theme.textTheme.titleMedium),
            const SizedBox(height: 4),
            Text('One step per line.', style: theme.textTheme.bodySmall),
            const SizedBox(height: 8),
            _field(_steps, 'Steps', hint: 'Rinse the rice until the water runs clear.', maxLines: 18),
            _field(_notes, 'Notes', maxLines: 6),
            _field(_source, 'Link to the original', hint: 'https://…', keyboard: TextInputType.url, caps: TextCapitalization.none),
          ],
        ),
      ),
    );
  }
}
