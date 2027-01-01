import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../state/app_state.dart';
import '../theme.dart';
import '../util/eating.dart';
import 'common.dart';

/// Under a day's meals: what they add up to, and what's left of the target.
class DaySum extends StatelessWidget {
  const DaySum({super.key, required this.total, this.target});

  final DayTotal total;
  final DayTarget? target;

  @override
  Widget build(BuildContext context) {
    if (total.meals == 0) return const SizedBox.shrink();
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final rest = against(total, target);
    final aim = target?.kcal;
    final over = aim != null && total.kcal > aim;
    final small = theme.textTheme.bodySmall;
    return Padding(
      padding: const EdgeInsets.fromLTRB(0, 8, 8, 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('${whole(total.kcal)} kcal', style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800)),
          if (aim != null)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(4),
                child: LinearProgressIndicator(
                  value: (total.kcal / aim).clamp(0, 1).toDouble(),
                  minHeight: 6,
                  backgroundColor: scheme.onSurface.withValues(alpha: 0.1),
                  color: over ? scheme.error : Palette.pistachio,
                ),
              ),
            ),
          Wrap(
            spacing: 14,
            runSpacing: 2,
            children: [
              if (rest.isEmpty) ...[
                Text('${whole(total.protein)} g protein', style: small),
                Text('${whole(total.carbs)} g net carbs', style: small),
              ] else
                for (final (words, tooMuch) in rest)
                  Text(words, style: small?.copyWith(color: tooMuch ? scheme.error : null, fontWeight: tooMuch ? FontWeight.w700 : null)),
              if (total.left > 0) Text('${total.left} ${total.left == 1 ? 'meal' : 'meals'} not counted', style: small),
            ],
          ),
        ],
      ),
    );
  }
}

/// Above the week: a day on average, and the way to the target.
class WeekSum extends StatelessWidget {
  const WeekSum({super.key, required this.days, required this.target, required this.onTarget});

  final List<DayTotal> days;
  final DayTarget target;
  final VoidCallback onTarget;

  @override
  Widget build(BuildContext context) {
    final mean = weekAverage(days);
    if (mean == null) return const SizedBox.shrink();
    final theme = Theme.of(context);
    Widget figure(String name, double value, String unit, [int? aim]) => Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(name, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodySmall),
              FittedBox(fit: BoxFit.scaleDown, child: Text('${whole(value)}$unit', style: theme.textTheme.titleLarge?.copyWith(fontSize: 20))),
              if (aim != null) Text('of ${whole(aim)}$unit', maxLines: 1, style: theme.textTheme.bodySmall),
            ],
          ),
        );
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Material(
        color: theme.colorScheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(20),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          key: const ValueKey('day-target'),
          onTap: onTarget,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 14, 12, 14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(child: Text('A day on average', style: theme.textTheme.titleMedium)),
                    Icon(Icons.track_changes_rounded, size: 18, color: theme.colorScheme.tertiary),
                    const SizedBox(width: 6),
                    Text(target.isEmpty ? 'Set a target' : 'Target', style: theme.textTheme.labelLarge?.copyWith(color: theme.colorScheme.tertiary)),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    figure('Calories', mean.kcal, '', target.kcal),
                    figure('Protein', mean.protein, ' g', target.protein),
                    figure('Net carbs', mean.carbs, ' g', target.carbs),
                    figure('Fat', mean.fat, ' g'),
                  ],
                ),
                const SizedBox(height: 8),
                Text(
                  'One serving of each meal, over ${mean.meals} planned ${mean.meals == 1 ? 'day' : 'days'}.'
                  '${mean.left == 0 ? '' : ' ${mean.left} ${mean.left == 1 ? 'meal' : 'meals'} not counted yet.'}',
                  style: theme.textTheme.bodySmall,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The new target, or null when it stays what it was.
Future<DayTarget?> editTarget(BuildContext context, DayTarget target) => openSheet<DayTarget>(context, (_) => _TargetSheet(target: target));

class _TargetSheet extends StatefulWidget {
  const _TargetSheet({required this.target});

  final DayTarget target;

  @override
  State<_TargetSheet> createState() => _TargetSheetState();
}

class _TargetSheetState extends State<_TargetSheet> {
  late final _kcal = TextEditingController(text: '${widget.target.kcal ?? ''}');
  late final _protein = TextEditingController(text: '${widget.target.protein ?? ''}');
  late final _carbs = TextEditingController(text: '${widget.target.carbs ?? ''}');
  bool _busy = false;

  @override
  void dispose() {
    _kcal.dispose();
    _protein.dispose();
    _carbs.dispose();
    super.dispose();
  }

  Future<void> _save({bool none = false}) async {
    int? of(TextEditingController field) => none ? null : int.tryParse(field.text);
    setState(() => _busy = true);
    try {
      final kept = await AppScope.read(context).api.put('/api/me/target', {'kcal': of(_kcal), 'protein': of(_protein), 'carbs': of(_carbs)});
      if (mounted) Navigator.pop(context, DayTarget.fromJson(kept));
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    Widget field(String name, TextEditingController text, String label, String hint) => Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: TextField(
            key: ValueKey('target-$name'),
            controller: text,
            keyboardType: TextInputType.number,
            inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(5)],
            decoration: InputDecoration(labelText: label, hintText: hint),
          ),
        );
    return SafeArea(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(20, 0, 20, 16 + MediaQuery.viewInsetsOf(context).bottom),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Your target for a day', style: theme.textTheme.headlineSmall),
            const SizedBox(height: 4),
            Text('Fill in only what you count. Only you see it.', style: theme.textTheme.bodyMedium),
            const SizedBox(height: 16),
            field('kcal', _kcal, 'Calories, at most', '2000'),
            field('protein', _protein, 'Protein in grams, at least', '100'),
            field('carbs', _carbs, 'Net carbs in grams, at most', '150'),
            Text('Net carbs are carbs without the fibre, as keto counts them. A meal counts once its nutrition is known: open the recipe and tap Nutrition.',
                style: theme.textTheme.bodySmall),
            const SizedBox(height: 14),
            Row(
              children: [
                TextButton(onPressed: _busy ? null : () => _save(none: true), child: const Text('No target')),
                const Spacer(),
                FilledButton(onPressed: _busy ? null : _save, child: const Text('Save')),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
