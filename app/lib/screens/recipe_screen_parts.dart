part of 'recipe_screen.dart';

// The pieces the recipe page is built from.

/// Text that takes the full width, so Persian lines up on the right and English on the left.
class _FullWidthText extends StatelessWidget {
  const _FullWidthText(this.text, {this.style});

  final String text;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) {
    return SizedBox(width: double.infinity, child: Text(text, style: style, textDirection: directionOf(text)));
  }
}

/// A white card on the light page, a lifted green one on the dark page.
class _Card extends StatelessWidget {
  const _Card({required this.child, this.padding = EdgeInsets.zero});

  final Widget child;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: padding,
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(20),
        boxShadow: softShadow(context, strength: 0.6),
      ),
      child: child,
    );
  }
}

/// The photo across the top, fading into the page, with a big play button when the video is saved.
class _Hero extends StatelessWidget {
  const _Hero({required this.image, required this.onPlay});

  final String? image;
  final VoidCallback? onPlay;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final picture = Stack(
      fit: StackFit.expand,
      children: [
        if (image == null) ColoredBox(color: scheme.primaryContainer) else NetImage(image),
        DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              stops: const [0, 0.3, 0.66, 1],
              colors: [
                const Color(0x66000000),
                const Color(0x00000000),
                scheme.surface.withValues(alpha: 0),
                scheme.surface,
              ],
            ),
          ),
        ),
        if (onPlay != null)
          Center(
            child: Semantics(
              button: true,
              label: 'Play the video',
              child: Container(
                width: 76,
                height: 76,
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.94),
                  shape: BoxShape.circle,
                  boxShadow: const [BoxShadow(color: Color(0x40000000), blurRadius: 24, offset: Offset(0, 8))],
                ),
                child: const Icon(Icons.play_arrow_rounded, size: 46, color: Palette.inkLight),
              ),
            ),
          ),
      ],
    );
    if (onPlay == null) return picture;
    return GestureDetector(onTap: onPlay, child: picture);
  }
}

/// A dark see-through circle behind the back, share and menu buttons, so they show on any photo.
class _RoundButton extends StatelessWidget {
  const _RoundButton({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(4),
      child: DecoratedBox(
        decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.38), shape: BoxShape.circle),
        child: child,
      ),
    );
  }
}

/// Where the recipe came from, as a saffron pill, and who posted it. Opens the original when there is one.
class _SourceLine extends StatelessWidget {
  const _SourceLine({required this.recipe});

  final Recipe recipe;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final social = recipe.sourceKind == 'instagram' || recipe.sourceKind == 'tiktok';
    final author = recipe.author.isEmpty ? '' : (social ? '@${recipe.author}' : recipe.author);
    final row = Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          padding: const EdgeInsets.fromLTRB(8, 5, 11, 5),
          decoration: BoxDecoration(color: scheme.primaryContainer, borderRadius: BorderRadius.circular(20)),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(sourceIcon(recipe.sourceKind), size: 15, color: scheme.onPrimaryContainer),
              const SizedBox(width: 5),
              Text(
                sourceName(recipe.sourceKind),
                style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: scheme.onPrimaryContainer),
              ),
            ],
          ),
        ),
        if (author.isNotEmpty) ...[
          const SizedBox(width: 8),
          Flexible(
            child: Text(author, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w600)),
          ),
        ],
        if (recipe.sourceUrl.isNotEmpty) ...[
          const SizedBox(width: 4),
          Icon(Icons.open_in_new, size: 14, color: scheme.onSurfaceVariant),
        ],
      ],
    );
    if (recipe.sourceUrl.isEmpty) return row;
    return InkWell(
      onTap: () => Native.openUrl(recipe.sourceUrl),
      borderRadius: BorderRadius.circular(20),
      child: Padding(padding: const EdgeInsets.symmetric(vertical: 4), child: row),
    );
  }
}

/// Prep, cook and servings as even tiles. The total shows only when prep or cook is missing.
class _Facts extends StatelessWidget {
  const _Facts({required this.recipe});

  final Recipe recipe;

  @override
  Widget build(BuildContext context) {
    final both = recipe.prepMinutes != null && recipe.cookMinutes != null;
    final facts = <(IconData, String, String)>[
      (Icons.schedule_rounded, 'Prep', minutesText(recipe.prepMinutes)),
      (Icons.local_fire_department_outlined, 'Cook', minutesText(recipe.cookMinutes)),
      if (!both) (Icons.schedule_rounded, 'Total', minutesText(recipe.totalMinutes)),
      if (recipe.servings != null) (Icons.restaurant_rounded, 'Serves', '${recipe.servings}') else (Icons.restaurant_rounded, 'Makes', recipe.yieldsText),
    ].where((fact) => fact.$3.isNotEmpty).toList();
    if (facts.isEmpty) return const SizedBox.shrink();
    final theme = Theme.of(context);
    final muted = theme.colorScheme.onSurfaceVariant;
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: Wrap(
        spacing: 18,
        runSpacing: 6,
        children: [
          for (final (icon, name, value) in facts)
            Text.rich(
              TextSpan(children: [
                WidgetSpan(alignment: PlaceholderAlignment.middle, child: Icon(icon, size: 17, color: muted)),
                TextSpan(text: '  $name ', style: TextStyle(color: muted, fontWeight: FontWeight.w500)),
                TextSpan(text: value),
              ]),
              style: theme.textTheme.titleSmall,
            ),
        ],
      ),
    );
  }
}

/// A colour for a kind of thing on a recipe: a pale or deep ground with its own ink, for light and for dark.
class _Tint {
  const _Tint(this.lightGround, this.lightInk, this.darkGround, this.darkInk, {this.lightFull, this.onDarkFull});

  final Color lightGround, lightInk, darkGround, darkInk;

  /// What is open now, filled with its colour: white on a deep one in the light, deep on a bright one (its ink) in the dark.
  final Color? lightFull, onDarkFull;

  // the three parts of a recipe
  static const ingredients = _Tint(Color(0xFFDAF0E0), Color(0xFF1F6B3A), Color(0xFF1C4230), Color(0xFF8FDDA8), lightFull: Color(0xFF2A7A45), onDarkFull: Color(0xFF0B2415));
  static const steps = _Tint(Color(0xFFFBE2D9), Color(0xFF9B3A1C), Color(0xFF4B2A20), Color(0xFFF7A48B), lightFull: Color(0xFFC04F2B), onDarkFull: Color(0xFF34140A));
  static const notes = _Tint(Color(0xFFDDE9FB), Color(0xFF24508F), Color(0xFF1D3350), Color(0xFF9CC0F7), lightFull: Color(0xFF2F62AE), onDarkFull: Color(0xFF0C1E38));

  static const protein = _Tint(Color(0xFFFBE0E8), Color(0xFF9C1F46), Color(0xFF4A2030), Color(0xFFFFA9C0));
  static const carbs = _Tint(Color(0xFFFBEBCB), Color(0xFF664705), Color(0xFF43350F), Color(0xFFFFD572));
  static const fat = _Tint(Color(0xFFDFE8FB), Color(0xFF26478F), Color(0xFF1E3157), Color(0xFFA9C6FF));
  static const plan = _Tint(Color(0xFFDDE9FB), Color(0xFF24508F), Color(0xFF1D3350), Color(0xFF9CC0F7));
  static const folder = _Tint(Color(0xFFEAE2FA), Color(0xFF5A3A9C), Color(0xFF33284F), Color(0xFFC9B0F5));
  static const cooked = _Tint(Color(0xFFFBE2D9), Color(0xFF9B3A1C), Color(0xFF4B2A20), Color(0xFFF7A48B));
  static const cheaper = _Tint(Color(0xFFDAF0E0), Color(0xFF1F6B3A), Color(0xFF1C4230), Color(0xFF8FDDA8));

  (Color, Color) full(BuildContext context) => Theme.of(context).brightness == Brightness.dark ? (darkInk, onDarkFull!) : (lightFull!, Colors.white);

  (Color, Color) of(BuildContext context) => Theme.of(context).brightness == Brightness.dark ? (darkGround, darkInk) : (lightGround, lightInk);
}

/// Calories, protein, carbs and fat, each in a colour of its own. Before they're known, one line to work them out.
class _Nutrition extends StatelessWidget {
  const _Nutrition({required this.estimate, required this.onTap});

  /// For what is being cooked, or null when there's nothing (or too little) to go by.
  final NutritionEstimate? estimate;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final shape = RoundedRectangleBorder(borderRadius: BorderRadius.circular(18));
    final now = estimate;
    if (now == null) {
      return Material(
        color: scheme.primaryContainer,
        shape: shape,
        child: InkWell(
          customBorder: shape,
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 13, 12, 13),
            child: Row(children: [
              Icon(Icons.pie_chart_outline_rounded, size: 20, color: scheme.onPrimaryContainer),
              const SizedBox(width: 10),
              Expanded(child: Text('Nutrition', style: theme.textTheme.titleMedium?.copyWith(color: scheme.onPrimaryContainer))),
              Icon(Icons.chevron_right_rounded, color: scheme.onPrimaryContainer),
            ]),
          ),
        ),
      );
    }
    Widget tile(int flex, String value, String name, Color ground, Color ink) => Expanded(
          flex: flex,
          child: Material(
            color: ground,
            shape: shape,
            child: InkWell(
              customBorder: shape,
              onTap: onTap,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(12, 11, 8, 11),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  _fits(Text(value, style: theme.textTheme.headlineSmall?.copyWith(fontSize: 23, height: 1.1, color: ink))),
                  const SizedBox(height: 2),
                  _fits(Text(name, style: theme.textTheme.bodySmall?.copyWith(fontSize: 12.5, fontWeight: FontWeight.w600, color: ink))),
                ]),
              ),
            ),
          ),
        );
    final (proteinGround, proteinInk) = _Tint.protein.of(context);
    final (carbsGround, carbsInk) = _Tint.carbs.of(context);
    final (fatGround, fatInk) = _Tint.fat.of(context);
    return Row(children: [
      tile(5, '${now.kcal.round()}', 'kcal each', scheme.primary, scheme.onPrimary),
      const SizedBox(width: 8),
      tile(4, '${now.protein.round()}g', 'Protein', proteinGround, proteinInk),
      const SizedBox(width: 8),
      tile(4, '${now.carbs.round()}g', 'Carbs', carbsGround, carbsInk),
      const SizedBox(width: 8),
      tile(4, '${now.fat.round()}g', 'Fat', fatGround, fatInk),
    ]);
  }

  /// Large letters or a number in the thousands: smaller, and never cut off.
  static Widget _fits(Widget text) => FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft, child: text);
}

class _Tag extends StatelessWidget {
  const _Tag({this.picture, required this.label, this.onTap, this.quiet = false});

  final String? picture;
  final String label;
  final VoidCallback? onTap;
  final bool quiet;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 7),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          if (picture != null) ...[Image.asset(picture!, width: 22, height: 22, excludeFromSemantics: true), const SizedBox(width: 6)],
          Text(label, style: theme.textTheme.titleSmall?.copyWith(color: quiet ? theme.colorScheme.onSurfaceVariant : null)),
        ]),
      ),
    );
  }
}

/// Something to do with the recipe: a round button in its own colour, with its name under it.
class _RoundAction extends StatelessWidget {
  const _RoundAction({required this.icon, required this.tint, required this.label, this.hint, required this.onTap});

  final IconData icon;
  final _Tint tint;
  final String label;

  /// What it does in full, for who holds it down or has the screen read out.
  final String? hint;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final (ground, ink) = tint.of(context);
    final button = InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Column(children: [
          Container(
            width: 56,
            height: 56,
            decoration: BoxDecoration(color: ground, shape: BoxShape.circle),
            child: Icon(icon, size: 25, color: ink),
          ),
          const SizedBox(height: 7),
          Text(label, textAlign: TextAlign.center, maxLines: 2, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall?.copyWith(fontSize: 13, fontWeight: FontWeight.w600)),
        ]),
      ),
    );
    return Expanded(child: hint == null ? button : Tooltip(message: hint!, child: button));
  }
}

/// Ingredients, Steps and Notes as one switch, the chosen part filled in ink.
class _Sections extends StatelessWidget {
  const _Sections({required this.selected, required this.onSelect});

  final int selected;
  final ValueChanged<int> onSelect;

  static const _parts = [
    (Icons.shopping_basket_outlined, 'Ingredients', _Tint.ingredients, 27),
    (Icons.checklist_rounded, 'Steps', _Tint.steps, 20),
    (Icons.sticky_note_2_outlined, 'Notes', _Tint.notes, 20),
  ];

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        for (final (i, (icon, label, tint, wide)) in _parts.indexed) ...[
          if (i > 0) const SizedBox(width: 8),
          Expanded(
            flex: wide,
            child: Builder(builder: (context) {
              final (ground, ink) = i == selected ? tint.full(context) : tint.of(context);
              return Semantics(
                button: true,
                selected: i == selected,
                child: GestureDetector(
                  onTap: () => onSelect(i),
                  behavior: HitTestBehavior.opaque,
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 180),
                    height: 52,
                    padding: const EdgeInsets.symmetric(horizontal: 8),
                    alignment: Alignment.center,
                    decoration: BoxDecoration(color: ground, borderRadius: BorderRadius.circular(18)),
                    child: FittedBox(
                      fit: BoxFit.scaleDown,
                      child: Row(mainAxisSize: MainAxisSize.min, children: [
                        Icon(icon, size: 20, color: ink),
                        const SizedBox(width: 7),
                        Text(label, style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: ink)),
                      ]),
                    ),
                  ),
                ),
              );
            }),
          ),
        ],
      ],
    );
  }
}

/// As written, metric or US, in the green of the ingredients.
class _UnitsSwitch extends StatelessWidget {
  const _UnitsSwitch({super.key, required this.units, required this.onPick});

  final Units units;
  final ValueChanged<Units> onPick;

  @override
  Widget build(BuildContext context) {
    final (ground, ink) = _Tint.ingredients.of(context);
    final (full, onFull) = _Tint.ingredients.full(context);
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(color: ground, borderRadius: BorderRadius.circular(17)),
      child: Row(children: [
        for (final (value, label) in const [(Units.asWritten, 'As written'), (Units.metric, 'Metric'), (Units.us, 'US')])
          Expanded(
            child: Semantics(
              button: true,
              selected: value == units,
              child: GestureDetector(
                onTap: () => onPick(value),
                behavior: HitTestBehavior.opaque,
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 180),
                  height: 44,
                  padding: const EdgeInsets.symmetric(horizontal: 6),
                  alignment: Alignment.center,
                  decoration: BoxDecoration(color: value == units ? full : Colors.transparent, borderRadius: BorderRadius.circular(13)),
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(label, style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: value == units ? onFull : ink)),
                  ),
                ),
              ),
            ),
          ),
      ]),
    );
  }
}

/// One step on the way: its number on a line that runs on to the next, its text with the foods in colour, and what it needs.
class _StepOnPath extends StatelessWidget {
  const _StepOnPath({required this.number, required this.text, required this.foods, required this.last, required this.below});

  final int number;
  final String text;
  final List<StepFood> foods;

  /// The line stops here.
  final bool last;
  final Widget below;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final (ground, ink) = _Tint.steps.of(context);
    final (full, onFull) = _Tint.steps.full(context);
    final words = <TextSpan>[];
    var at = 0;
    for (final food in foods) {
      words
        ..add(TextSpan(text: text.substring(at, food.start)))
        ..add(TextSpan(text: text.substring(food.start, food.end), style: TextStyle(color: ink, fontWeight: FontWeight.w700)));
      at = food.end;
    }
    words.add(TextSpan(text: text.substring(at)));
    return Stack(
      children: [
        if (!last)
          Positioned(
            left: 19,
            top: 46,
            bottom: 4,
            child: Container(width: 3, decoration: BoxDecoration(color: ground, borderRadius: BorderRadius.circular(3))),
          ),
        Padding(
          padding: EdgeInsets.only(bottom: last ? 8 : 24),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 41,
                height: 41,
                padding: const EdgeInsets.all(6),
                alignment: Alignment.center,
                decoration: BoxDecoration(color: full, shape: BoxShape.circle),
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Text('$number', style: TextStyle(fontFamily: titleFont, fontWeight: FontWeight.w800, fontSize: 18, height: 1.1, color: onFull)),
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SizedBox(
                        width: double.infinity,
                        child: Text.rich(TextSpan(children: words), textDirection: directionOf(text), style: theme.textTheme.bodyLarge),
                      ),
                      below,
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

/// An ingredient a step needs: its picture, and how much or what.
class _Need extends StatelessWidget {
  const _Need({required this.picture, required this.label});

  final String picture;
  final String label;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.fromLTRB(7, 5, 13, 5),
      decoration: BoxDecoration(color: theme.colorScheme.surfaceContainerLowest, borderRadius: BorderRadius.circular(99)),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Image.asset(picture, width: 24, height: 24, excludeFromSemantics: true),
        const SizedBox(width: 7),
        Flexible(child: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleSmall?.copyWith(fontSize: 13.5))),
      ]),
    );
  }
}

class _AmountStepper extends StatelessWidget {
  const _AmountStepper({required this.label, required this.onChange});

  final String label;
  final void Function(int) onChange;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(24),
        boxShadow: softShadow(context, strength: 0.6),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          IconButton(visualDensity: VisualDensity.compact, tooltip: 'Fewer', onPressed: () => onChange(-1), icon: const Icon(Icons.remove_rounded)),
          Text(label, style: theme.textTheme.titleSmall),
          IconButton(visualDensity: VisualDensity.compact, tooltip: 'More', onPressed: () => onChange(1), icon: const Icon(Icons.add_rounded)),
        ],
      ),
    );
  }
}

/// One ingredient, laid out like Osta: its picture, what it is, the amount in its own column, and a tick circle
/// on the right for picking it for the grocery list.
class _IngredientRow extends StatelessWidget {
  const _IngredientRow({required this.text, required this.alsoCalled, required this.picked, required this.divider, required this.onTap});

  final String text;

  /// The same food in other words, for its picture.
  final List<String> alsoCalled;
  final bool picked;
  final bool divider;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final (amount, name) = splitAmount(text);
    return Semantics(
      checked: picked,
      child: InkWell(
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 10),
          decoration: divider ? BoxDecoration(border: Border(bottom: BorderSide(color: scheme.outlineVariant))) : null,
          child: Row(
            children: [
              Image.asset(ingredientIcon(name, alsoCalled), width: 34, height: 34, excludeFromSemantics: true),
              const SizedBox(width: 12),
              Expanded(child: Text(name, textDirection: directionOf(name), style: theme.textTheme.bodyLarge)),
              if (amount.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(left: 12),
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 140),
                    child: Text(amount, textAlign: TextAlign.end, style: theme.textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w700, color: _Tint.ingredients.of(context).$2)),
                  ),
                ),
              AnimatedContainer(
                duration: const Duration(milliseconds: 150),
                width: 24,
                height: 24,
                margin: const EdgeInsets.only(left: 12),
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: picked ? Palette.saffron : Colors.transparent,
                  border: Border.all(color: picked ? Palette.saffron : scheme.outline.withValues(alpha: 0.6), width: 2),
                ),
                child: picked ? const Icon(Icons.check, size: 16, color: Palette.onSaffron) : null,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The bar fixed to the bottom. With nothing picked: "Add all" (every ingredient to the grocery list) and Start cooking.
/// With ingredients picked: one big "Add 3 to groceries" button, and a cross to unpick them.
class _CookBar extends StatelessWidget {
  const _CookBar({required this.picked, required this.onGroceries, required this.onClearPicks, required this.onCook});

  final int picked;
  final VoidCallback onGroceries;
  final VoidCallback onClearPicks;
  final VoidCallback? onCook;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final dark = Theme.of(context).brightness == Brightness.dark;
    const label = TextStyle(fontFamily: bodyFont, fontSize: 16, fontWeight: FontWeight.w800);
    final List<Widget> buttons;
    if (picked > 0) {
      buttons = [
        IconButton.filledTonal(
          tooltip: 'Unpick all',
          onPressed: onClearPicks,
          style: IconButton.styleFrom(
            fixedSize: const Size(56, 56),
            backgroundColor: scheme.surfaceContainerLow,
            foregroundColor: scheme.onSurface,
          ),
          icon: const Icon(Icons.close_rounded),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: FilledButton.icon(
            onPressed: onGroceries,
            style: FilledButton.styleFrom(
              minimumSize: const Size.fromHeight(56),
              backgroundColor: Palette.saffron,
              foregroundColor: Palette.onSaffron,
              textStyle: label,
            ),
            icon: const Icon(Icons.add_shopping_cart_rounded),
            label: Text('Add $picked to groceries'),
          ),
        ),
      ];
    } else {
      buttons = [
        FilledButton.icon(
          onPressed: onGroceries,
          style: FilledButton.styleFrom(
            minimumSize: const Size(0, 56),
            padding: const EdgeInsets.symmetric(horizontal: 18),
            backgroundColor: scheme.surfaceContainerLow,
            foregroundColor: scheme.onSurface,
            textStyle: label,
          ),
          icon: const Icon(Icons.shopping_basket_outlined),
          label: const Text('Add all'),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: FilledButton.icon(
            onPressed: onCook,
            style: FilledButton.styleFrom(
              minimumSize: const Size.fromHeight(56),
              backgroundColor: Palette.saffron,
              foregroundColor: Palette.onSaffron,
              textStyle: label,
            ),
            icon: const Icon(Icons.local_fire_department_rounded),
            label: const Text('Start cooking'),
          ),
        ),
      ];
    }
    return Container(
      decoration: BoxDecoration(
        color: scheme.surfaceContainerLowest,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(28)),
        boxShadow: dark ? null : [BoxShadow(color: Palette.inkLight.withValues(alpha: 0.08), blurRadius: 24, offset: const Offset(0, -6))],
      ),
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
          child: Row(children: buttons),
        ),
      ),
    );
  }
}

class _NutritionGrid extends StatelessWidget {
  const _NutritionGrid({required this.nutrition});

  final Map<String, String> nutrition;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Wrap(
      spacing: 10,
      runSpacing: 10,
      children: [
        for (final entry in nutrition.entries)
          Container(
            constraints: const BoxConstraints(minWidth: 100),
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            decoration: BoxDecoration(
              color: theme.colorScheme.surfaceContainerLowest,
              borderRadius: BorderRadius.circular(16),
              boxShadow: softShadow(context, strength: 0.6),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(entry.key, style: theme.textTheme.bodySmall),
                Text(entry.value, style: theme.textTheme.titleMedium),
              ],
            ),
          ),
      ],
    );
  }
}

/// Your own note on the recipe, above everything else in Notes. Only you see it.
class _MyNote extends StatelessWidget {
  const _MyNote({required this.note, required this.onTap});

  final String note;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return Material(
      key: const ValueKey('my-note'),
      color: scheme.primaryContainer,
      borderRadius: BorderRadius.circular(20),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.edit_note_rounded, color: scheme.onPrimaryContainer),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      note.isEmpty ? 'Add your own note' : 'Your note',
                      style: theme.textTheme.titleSmall?.copyWith(color: scheme.onPrimaryContainer),
                    ),
                    const SizedBox(height: 2),
                    if (note.isEmpty)
                      Text('Like "less salt next time". Only you see it.', style: theme.textTheme.bodySmall?.copyWith(color: scheme.onPrimaryContainer))
                    else
                      _FullWidthText(note, style: theme.textTheme.bodyLarge?.copyWith(color: scheme.onPrimaryContainer)),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
