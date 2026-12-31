import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/foreground.dart';
import '../util/units.dart';
import 'common.dart';

const _carbsColor = Color(0xFFE39B12);
const _proteinColor = Color(0xFFD0436B);
const _fatColor = Color(0xFF4F7BD9);

/// Calories per serving with their share of a 2,000 kcal day, then carbs, protein and fat as rings showing
/// how much of the calories each one gives.
class NutritionCard extends StatelessWidget {
  const NutritionCard({super.key, required this.estimate});

  final NutritionEstimate estimate;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final (carbShare, proteinShare, fatShare) = estimate.calorieShares;
    final daily = estimate.dailyPercent;
    final extras = [
      if (estimate.fiber > 0) 'Fiber ${_grams(estimate.fiber)}',
      if (estimate.sugar > 0) 'Sugar ${_grams(estimate.sugar)}',
      if (estimate.sodium > 0) 'Sodium ${estimate.sodium.round()} mg',
    ];
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(24),
        boxShadow: softShadow(context, strength: 0.7),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Calories', style: theme.textTheme.titleSmall?.copyWith(color: _proteinColor)),
                    const SizedBox(height: 2),
                    Text('${estimate.kcal.round()} kcal', style: theme.textTheme.headlineMedium),
                    Text(
                      estimate.servings > 1
                          ? 'Per serving · serves ${estimate.servings}\n${_thousands(estimate.wholeKcal)} kcal for all ${estimate.servings}'
                          : 'For the whole recipe',
                      key: const ValueKey('nutrition-servings'),
                      style: theme.textTheme.bodySmall,
                    ),
                    const SizedBox(height: 12),
                    ClipRRect(
                      borderRadius: BorderRadius.circular(6),
                      child: LinearProgressIndicator(
                        value: (daily / 100).clamp(0.0, 1.0).toDouble(),
                        minHeight: 10,
                        color: _proteinColor,
                        backgroundColor: scheme.surfaceContainerLow,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Text('$daily% of a 2,000 kcal day', style: theme.textTheme.bodySmall),
                  ],
                ),
              ),
              const SizedBox(width: 16),
              _Ring(percent: daily, color: _proteinColor, size: 92, label: '$daily%'),
            ],
          ),
          if (estimate.leftOut.isNotEmpty) ...[
            const SizedBox(height: 14),
            Text(
              "Too low: ${estimate.leftOut.map((item) => item.text).join(', ')} isn't counted, because it wasn't found in the food table.",
              key: const ValueKey('nutrition-too-low'),
              style: theme.textTheme.bodyMedium?.copyWith(color: scheme.error, fontWeight: FontWeight.w600),
            ),
          ],
          const Padding(padding: EdgeInsets.symmetric(vertical: 18), child: Divider()),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              _Macro(label: 'Carbs', grams: estimate.carbs, share: carbShare, color: _carbsColor),
              _Macro(label: 'Protein', grams: estimate.protein, share: proteinShare, color: _proteinColor),
              _Macro(label: 'Fat', grams: estimate.fat, share: fatShare, color: _fatColor),
            ],
          ),
          if (extras.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text(extras.join('   '), style: theme.textTheme.bodyMedium?.copyWith(color: scheme.onSurfaceVariant)),
          ],
          const SizedBox(height: 14),
          Text(
            'From ${estimate.source.isEmpty ? 'USDA FoodData Central' : estimate.source}. '
            '${estimate.matched} of ${estimate.total} ingredients matched; amounts are estimates.',
            style: theme.textTheme.bodySmall,
          ),
        ],
      ),
    );
  }
}

String _grams(double value) => value >= 10 ? '${value.round()} g' : '${value.toStringAsFixed(1)} g';

/// 3296.4 → "3,296".
String _thousands(double value) => value.round().toString().replaceAllMapped(RegExp(r'\B(?=(\d{3})+$)'), (_) => ',');

class _Ring extends StatelessWidget {
  const _Ring({required this.percent, required this.color, required this.size, required this.label});

  final int percent;
  final Color color;
  final double size;
  final String label;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: size,
      height: size,
      child: Stack(
        alignment: Alignment.center,
        children: [
          SizedBox(
            width: size,
            height: size,
            child: CircularProgressIndicator(
              value: (percent / 100).clamp(0.0, 1.0).toDouble(),
              strokeWidth: size / 11,
              strokeCap: StrokeCap.round,
              color: color,
              backgroundColor: color.withValues(alpha: 0.14),
            ),
          ),
          Text(label, style: TextStyle(fontFamily: titleFont, fontWeight: FontWeight.w800, fontSize: size / 4.6, color: color)),
        ],
      ),
    );
  }
}

class _Macro extends StatelessWidget {
  const _Macro({required this.label, required this.grams, required this.share, required this.color});

  final String label;
  final double grams;
  final int share;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      children: [
        _Ring(percent: share, color: color, size: 70, label: '$share%'),
        const SizedBox(height: 8),
        Text(_grams(grams), style: theme.textTheme.titleMedium),
        Text(label, style: theme.textTheme.bodyMedium?.copyWith(color: color, fontWeight: FontWeight.w700)),
      ],
    );
  }
}

/// Shows a recipe's nutrition in a sheet. When there is none yet it is worked out first: the AI names and weighs
/// each ingredient (a few seconds on a cloud AI, a minute or two on a small Ollama), and the numbers come from
/// the USDA table. [onMade] runs when new numbers are saved, so the recipe page can show them too.
/// [factor] and [servings] are what the recipe page is cooking (2 servings of a recipe for 4 is 0.5 and 2), so
/// the numbers and each ingredient follow them; [units] shows the ingredients the way the page does.
Future<void> showNutrition(
  BuildContext context, {
  required int recipeId,
  NutritionEstimate? existing,
  required bool canWorkOut,
  required VoidCallback onMade,
  double factor = 1,
  int? servings,
  Units units = Units.asWritten,
}) {
  return openSheet<void>(
    context,
    (sheet) => _NutritionSheet(
      recipeId: recipeId,
      existing: existing,
      canWorkOut: canWorkOut,
      onMade: onMade,
      factor: factor,
      servings: servings,
      units: units,
    ),
  );
}

class _NutritionSheet extends StatefulWidget {
  const _NutritionSheet({
    required this.recipeId,
    required this.existing,
    required this.canWorkOut,
    required this.onMade,
    required this.factor,
    required this.servings,
    required this.units,
  });

  final int recipeId;
  final NutritionEstimate? existing;
  final bool canWorkOut;
  final VoidCallback onMade;
  final double factor;
  final int? servings;
  final Units units;

  @override
  State<_NutritionSheet> createState() => _NutritionSheetState();
}

class _NutritionSheetState extends State<_NutritionSheet> {
  NutritionEstimate? _estimate;
  bool _working = false;
  String? _problem;
  Timer? _poll;
  bool _asking = false;

  @override
  void initState() {
    super.initState();
    _estimate = widget.existing;
    if (_estimate == null && widget.canWorkOut) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _start());
    }
  }

  @override
  void dispose() {
    _poll?.cancel();
    super.dispose();
  }

  Future<void> _start() async {
    final api = AppScope.read(context).api;
    setState(() {
      _working = true;
      _problem = null;
    });
    try {
      await api.post('/api/recipes/${widget.recipeId}/nutrition', const {});
    } catch (e) {
      if (mounted) {
        setState(() {
          _working = false;
          _problem = e.toString();
        });
      }
      return;
    }
    _poll?.cancel();
    _poll = Timer.periodic(const Duration(seconds: 2), (_) {
      if (appInForeground) _check(api);
    });
  }

  Future<void> _check(Api api) async {
    if (_asking) return;
    _asking = true;
    try {
      final data = await api.get('/api/recipes/${widget.recipeId}/nutrition') as Map;
      if (!mounted) return;
      final status = data['status'];
      if (status == 'done' && data['estimate'] is Map) {
        _poll?.cancel();
        setState(() {
          _working = false;
          _estimate = NutritionEstimate.fromJson(Map<String, dynamic>.from(data['estimate'] as Map));
        });
        widget.onMade();
      } else if (status == 'failed' || status == 'idle') {
        _poll?.cancel();
        setState(() {
          _working = false;
          _problem = (data['message'] ?? '').toString().isEmpty ? "Couldn't work out the nutrition. Try again." : data['message'].toString();
        });
      }
    } catch (_) {
      // A missed check is fine: the next one comes in two seconds.
    } finally {
      _asking = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final estimate = _estimate;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Nutrition', style: theme.textTheme.headlineSmall),
            const SizedBox(height: 14),
            if (_working)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 40),
                child: Center(
                  child: Column(
                    children: [
                      const CircularProgressIndicator(),
                      const SizedBox(height: 18),
                      Text('Working out the nutrition…', style: theme.textTheme.titleMedium),
                      const SizedBox(height: 6),
                      Text(
                        'Weighing each ingredient and looking it up in the USDA food table.',
                        textAlign: TextAlign.center,
                        style: theme.textTheme.bodySmall,
                      ),
                    ],
                  ),
                ),
              )
            else if (estimate != null) ...[
              NutritionCard(estimate: estimate.forCooking(factor: widget.factor, servings: widget.servings)),
              const SizedBox(height: 8),
              Theme(
                data: theme.copyWith(dividerColor: Colors.transparent),
                child: ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  title: Text('Ingredient by ingredient', style: theme.textTheme.titleSmall),
                  children: [
                    for (final item in estimate.items)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 6),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    showIngredient(item.text, factor: widget.factor, units: widget.units, grams: item.grams),
                                    style: theme.textTheme.bodyMedium,
                                  ),
                                  Text(
                                    item.food.isEmpty ? 'Not matched' : '${item.food} · ${(item.grams * widget.factor).round()} g',
                                    style: theme.textTheme.bodySmall,
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 12),
                            Text(
                              item.food.isEmpty ? '–' : '${(item.kcal * widget.factor).round()} kcal',
                              style: theme.textTheme.titleSmall,
                            ),
                          ],
                        ),
                      ),
                  ],
                ),
              ),
            ],
            if (_problem != null) ...[
              const SizedBox(height: 8),
              Text(_problem!, style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.error)),
            ],
            if (widget.canWorkOut && !_working) ...[
              const SizedBox(height: 12),
              OutlinedButton.icon(
                onPressed: _start,
                icon: const Icon(Icons.refresh_rounded),
                label: Text(estimate == null ? 'Work out nutrition' : 'Work it out again'),
              ),
            ] else if (!widget.canWorkOut && estimate == null)
              Text('Turn on an AI in Settings → Smart import to work out nutrition.', style: theme.textTheme.bodyMedium),
          ],
        ),
      ),
    );
  }
}
