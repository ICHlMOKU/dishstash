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
    final facts = <(String, String)>[
      ('Prep', minutesText(recipe.prepMinutes)),
      ('Cook', minutesText(recipe.cookMinutes)),
      if (!both) ('Total', minutesText(recipe.totalMinutes)),
      if (recipe.servings != null) ('Serves', '${recipe.servings}') else ('Makes', recipe.yieldsText),
      // without its biggest ingredients the number would be far too low
      if (recipe.nutritionEstimate case final estimate? when estimate.leftOut.isEmpty) ('Calories', '${estimate.kcal.round()}'),
    ].where((fact) => fact.$2.isNotEmpty).toList();
    if (facts.isEmpty) return const SizedBox.shrink();
    final theme = Theme.of(context);
    return Row(
      children: [
        for (var i = 0; i < facts.length; i++) ...[
          if (i > 0) const SizedBox(width: 8),
          Expanded(
            child: _Card(
              padding: const EdgeInsets.fromLTRB(12, 10, 12, 11),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(facts[i].$1, style: theme.textTheme.bodySmall),
                  const SizedBox(height: 2),
                  Text(facts[i].$2, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleMedium),
                ],
              ),
            ),
          ),
        ],
      ],
    );
  }
}

class _ActionPill extends StatelessWidget {
  const _ActionPill({this.icon, this.picture, required this.label, required this.onTap});

  /// One of the two goes in front of the label.
  final IconData? icon;
  final String? picture;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return Material(
      color: scheme.surfaceContainerLow,
      shape: const StadiumBorder(),
      child: InkWell(
        customBorder: const StadiumBorder(),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 10, 16, 10),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              picture != null
                  ? Image.asset(picture!, width: 20, height: 20, excludeFromSemantics: true)
                  : Icon(icon, size: 18, color: scheme.onSurface),
              const SizedBox(width: 7),
              Text(label, style: theme.textTheme.titleSmall),
            ],
          ),
        ),
      ),
    );
  }
}

/// Ingredients, Steps and Notes as one switch, the chosen part filled in ink.
class _Sections extends StatelessWidget {
  const _Sections({required this.labels, required this.selected, required this.onSelect});

  final List<String> labels;
  final int selected;
  final ValueChanged<int> onSelect;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(color: scheme.surfaceContainerLow, borderRadius: BorderRadius.circular(18)),
      child: Row(
        children: [
          for (var i = 0; i < labels.length; i++)
            Expanded(
              child: Semantics(
                button: true,
                selected: i == selected,
                child: GestureDetector(
                  onTap: () => onSelect(i),
                  behavior: HitTestBehavior.opaque,
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 180),
                    height: 42,
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      color: i == selected ? scheme.onSurface : Colors.transparent,
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Text(
                      labels[i],
                      style: TextStyle(
                        fontSize: 14.5,
                        fontWeight: FontWeight.w700,
                        color: i == selected ? scheme.surface : scheme.onSurfaceVariant,
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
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
                    child: Text(amount, textAlign: TextAlign.end, style: theme.textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w700, color: scheme.tertiary)),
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
