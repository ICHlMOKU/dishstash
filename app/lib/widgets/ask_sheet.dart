import 'package:material_ui/material_ui.dart';

import '../theme.dart';
import '../util/format.dart';
import '../util/questions.dart';
import 'common.dart';

/// "Ask while you cook": what was asked so far, and a place to ask more.
Future<void> showAsk(BuildContext context, Questions questions) => openSheet<void>(context, (_) => _AskSheet(questions));

class _AskSheet extends StatefulWidget {
  const _AskSheet(this.questions);

  final Questions questions;

  @override
  State<_AskSheet> createState() => _AskSheetState();
}

class _AskSheetState extends State<_AskSheet> {
  static const _ideas = ["How do I know it's done?", 'What can I use instead?', 'Can I make this ahead?', 'What does this step mean?'];

  final _input = TextEditingController();
  final _scroll = ScrollController();

  @override
  void initState() {
    super.initState();
    widget.questions.addListener(_changed);
  }

  @override
  void dispose() {
    widget.questions.removeListener(_changed);
    _input.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _changed() {
    setState(() {});
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) _scroll.animateTo(_scroll.position.maxScrollExtent, duration: const Duration(milliseconds: 220), curve: Curves.easeOut);
    });
  }

  void _send(String text) {
    final question = text.trim();
    if (question.isEmpty || widget.questions.waiting) return;
    _input.clear();
    widget.questions.ask(question);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final said = widget.questions.said;
    return SafeArea(
      child: Padding(
        padding: EdgeInsets.fromLTRB(20, 0, 20, 16 + MediaQuery.viewInsetsOf(context).bottom),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Ask while you cook', style: theme.textTheme.headlineSmall),
            const SizedBox(height: 10),
            Flexible(
              child: SingleChildScrollView(
                controller: _scroll,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (said.isEmpty) ...[
                      Text(
                        'Your AI has the recipe, your amounts and this step in front of it.',
                        style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                      ),
                      const SizedBox(height: 12),
                      Wrap(spacing: 8, runSpacing: 4, children: [for (final idea in _ideas) ActionChip(label: Text(idea), onPressed: () => _send(idea))]),
                    ],
                    for (final one in said) ...[
                      _bubble(theme, one.question, mine: true),
                      _bubble(theme, one.answer, failed: one.failed),
                    ],
                  ],
                ),
              ),
            ),
            const SizedBox(height: 14),
            TextField(
              key: const ValueKey('ask-field'),
              controller: _input,
              autofocus: said.isEmpty,
              maxLength: 400,
              minLines: 1,
              maxLines: 3,
              textInputAction: TextInputAction.send,
              textCapitalization: TextCapitalization.sentences,
              onSubmitted: _send,
              decoration: fieldDecoration(
                context,
                hint: 'Can I use yogurt instead?',
                suffix: IconButton(icon: const Icon(Icons.send_rounded), tooltip: 'Ask', onPressed: widget.questions.waiting ? null : () => _send(_input.text)),
              ).copyWith(counterText: ''),
            ),
            const SizedBox(height: 10),
            Text('An AI can be wrong. When in doubt about whether food is safe, go by its temperature.', style: theme.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }

  Widget _bubble(ThemeData theme, String? text, {bool mine = false, bool failed = false}) {
    final scheme = theme.colorScheme;
    return Align(
      alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        margin: EdgeInsets.only(bottom: 10, left: mine ? 40 : 0, right: mine ? 0 : 40),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        decoration: BoxDecoration(
          color: mine ? scheme.primaryContainer : (failed ? null : scheme.surfaceContainerLow),
          border: failed ? Border.all(color: scheme.outlineVariant) : null,
          borderRadius: BorderRadius.only(
            topLeft: const Radius.circular(20),
            topRight: const Radius.circular(20),
            bottomLeft: Radius.circular(mine ? 20 : 6),
            bottomRight: Radius.circular(mine ? 6 : 20),
          ),
        ),
        child: text == null
            ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2.5))
            : Text(
                text,
                textDirection: directionOf(text),
                style: theme.textTheme.bodyLarge?.copyWith(color: mine ? scheme.onPrimaryContainer : (failed ? scheme.onSurfaceVariant : null)),
              ),
      ),
    );
  }
}
