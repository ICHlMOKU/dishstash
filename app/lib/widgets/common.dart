import 'package:material_ui/material_ui.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/eating.dart';
import '../util/format.dart';
import '../util/kept_image.dart';

/// A photo from the server, with a calm sage block while it loads or when there is none.
class NetImage extends StatelessWidget {
  const NetImage(this.path, {super.key, this.fit = BoxFit.cover, this.icon = Icons.restaurant_outlined});

  final String? path;
  final BoxFit fit;
  final IconData icon;

  /// Screenshot tests supply their own pictures here instead of loading them from the server.
  static ImageProvider Function(String url)? debugImageProvider;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final placeholder = Container(
      color: scheme.surfaceContainerLow,
      alignment: Alignment.center,
      child: Icon(icon, color: scheme.outline, size: 32),
    );
    if (path == null || path!.isEmpty) return placeholder;
    final url = AppScope.read(context).api.imageUrl(path);
    final provider = debugImageProvider;
    if (provider != null) {
      return Image(image: provider(url), fit: fit, gaplessPlayback: true, errorBuilder: (context, error, stack) => placeholder);
    }
    return Image(
      image: KeptImage(url),
      fit: fit,
      gaplessPlayback: true,
      errorBuilder: (context, error, stack) => placeholder,
      frameBuilder: (context, child, frame, wasSynchronouslyLoaded) {
        if (wasSynchronouslyLoaded || frame != null) return child;
        return placeholder;
      },
    );
  }
}

/// A recipe tile: a card with the photo on top, where it came from on the photo, then the title and how long it takes.
class RecipeCard extends StatelessWidget {
  const RecipeCard({super.key, required this.recipe, required this.onTap, this.onLongPress, this.selected});

  final RecipeSummary recipe;
  final VoidCallback onTap;
  final VoidCallback? onLongPress;
  final bool? selected;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final scaler = MediaQuery.textScalerOf(context);
    final minutes = minutesText(recipe.totalMinutes);
    // The title always gets room for two lines and the time one, so photos in the same row line up;
    // the photo takes whatever height is left, so the tile never spills out of its space.
    final titleHeight = scaler.scale(15) * 1.25 * 2 + 1;
    final metaHeight = scaler.scale(13) * 1.4 + 1;
    // no box around it: the photo is the card, with its name underneath
    return Material(
      type: MaterialType.transparency,
      child: InkWell(
        onTap: onTap,
        onLongPress: onLongPress,
        borderRadius: BorderRadius.circular(20),
        child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(20),
                  child: Stack(
                  fit: StackFit.expand,
                  children: [
                    NetImage(recipe.image),
                    if (recipe.hasVideo) const Positioned(top: 10, left: 10, child: PlayMark()),
                    if (selected != null)
                      Positioned(
                        top: 8,
                        right: 8,
                        child: Container(
                          width: 28,
                          height: 28,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: selected! ? Palette.saffron : Colors.white.withValues(alpha: 0.9),
                            border: Border.all(color: selected! ? Palette.saffron : Palette.mutedLight, width: 2),
                          ),
                          child: selected! ? const Icon(Icons.check, size: 18, color: Palette.onSaffron) : null,
                        ),
                      ),
                  ],
                ),
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(4, 10, 4, 0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SizedBox(
                      height: titleHeight,
                      child: Text(
                        recipe.title,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.titleSmall?.copyWith(fontSize: 15, height: 1.25),
                      ),
                    ),
                    const SizedBox(height: 4),
                    SizedBox(
                      height: metaHeight,
                      child: minutes.isEmpty && recipe.stars == null
                          ? null
                          : Row(
                              children: [
                                if (minutes.isNotEmpty) ...[
                                  Icon(Icons.schedule_rounded, size: 14, color: scheme.onSurfaceVariant),
                                  const SizedBox(width: 4),
                                  Flexible(child: Text(minutes, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodySmall)),
                                  const SizedBox(width: 10),
                                ],
                                if (recipe.stars != null) GivenStars(recipe.stars!),
                              ],
                            ),
                    ),
                  ],
                ),
              ),
            ],
        ),
      ),
    );
  }
}

/// The stars somebody gave a recipe, as one star and a number.
class GivenStars extends StatelessWidget {
  const GivenStars(this.stars, {super.key});

  final double stars;

  @override
  Widget build(BuildContext context) => Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.star_rounded, size: 16, color: Palette.saffron, semanticLabel: 'Stars:'),
          const SizedBox(width: 2),
          Text(starsText(stars), style: Theme.of(context).textTheme.bodySmall),
        ],
      );
}

/// The mark on a photo that the recipe has its video. Where it came from is on the recipe itself.
class PlayMark extends StatelessWidget {
  const PlayMark({super.key, this.size = 28});

  final double size;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: 'With video',
      child: Container(
        width: size,
        height: size,
        decoration: const BoxDecoration(shape: BoxShape.circle, color: Color(0x99101A17)),
        child: Icon(Icons.play_arrow_rounded, size: size * 0.68, color: Colors.white),
      ),
    );
  }
}

/// Two-column grid of recipe cards.
class RecipeGrid extends StatelessWidget {
  const RecipeGrid({super.key, required this.recipes, required this.onTap, this.onLongPress, this.selectedIds, this.bottomPadding = 120});

  final List<RecipeSummary> recipes;
  final void Function(RecipeSummary) onTap;
  final void Function(RecipeSummary)? onLongPress;
  final Set<int>? selectedIds;

  /// Room left under the last row, so a floating button never covers it.
  final double bottomPadding;

  @override
  Widget build(BuildContext context) {
    return SliverPadding(
      padding: EdgeInsets.fromLTRB(16, 4, 16, bottomPadding),
      sliver: SliverGrid(
        gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
          maxCrossAxisExtent: 240,
          mainAxisSpacing: 20,
          crossAxisSpacing: 14,
          childAspectRatio: 0.72,
        ),
        delegate: SliverChildBuilderDelegate(
          (context, index) {
            final recipe = recipes[index];
            return RecipeCard(
              recipe: recipe,
              onTap: () => onTap(recipe),
              onLongPress: onLongPress == null ? null : () => onLongPress!(recipe),
              selected: selectedIds?.contains(recipe.id),
            );
          },
          childCount: recipes.length,
        ),
      ),
    );
  }
}

/// What to show when a screen has nothing yet: a short line and the action that fills it.
class EmptyState extends StatelessWidget {
  const EmptyState({super.key, required this.icon, required this.title, required this.message, this.action});

  final IconData icon;
  final String title;
  final String message;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(32, 48, 32, 48),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 72,
            height: 72,
            decoration: BoxDecoration(color: theme.colorScheme.primaryContainer, shape: BoxShape.circle),
            child: Icon(icon, size: 34, color: theme.colorScheme.onPrimaryContainer),
          ),
          const SizedBox(height: 18),
          Text(title, textAlign: TextAlign.center, style: theme.textTheme.titleLarge),
          const SizedBox(height: 8),
          Text(message, textAlign: TextAlign.center, style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
          if (action != null) ...[const SizedBox(height: 20), action!],
        ],
      ),
    );
  }
}

/// A screen title in the heading font, used at the top of each tab.
class PageTitle extends StatelessWidget {
  const PageTitle(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) => Text(text, style: Theme.of(context).textTheme.headlineMedium);
}

void showMessage(BuildContext context, String message) {
  final messenger = ScaffoldMessenger.maybeOf(context);
  if (messenger == null) return;
  messenger.hideCurrentSnackBar();
  messenger.showSnackBar(SnackBar(content: Text(message), behavior: SnackBarBehavior.floating));
}

/// A message with something to tap, such as Undo. It goes by itself after a while, and with its cross: one with a button would
/// otherwise stay until the button is tapped.
void showOffer(ScaffoldMessengerState messenger, String message, {required String label, required VoidCallback onPressed}) {
  messenger.hideCurrentSnackBar();
  messenger.showSnackBar(SnackBar(
    content: Text(message),
    behavior: SnackBarBehavior.floating,
    persist: false,
    duration: const Duration(seconds: 7),
    showCloseIcon: true,
    action: SnackBarAction(label: label, onPressed: onPressed),
  ));
}

void showError(BuildContext context, Object error) {
  showMessage(context, error is ApiException ? error.message : 'Something went wrong: $error');
}

Future<bool> confirm(BuildContext context, {required String title, required String message, required String action, bool danger = false}) async {
  final result = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(title),
      content: Text(message),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
        FilledButton(
          style: danger ? FilledButton.styleFrom(backgroundColor: Palette.pomegranate, foregroundColor: Colors.white) : null,
          onPressed: () => Navigator.pop(context, true),
          child: Text(action),
        ),
      ],
    ),
  );
  return result ?? false;
}

/// Asks for one line (or several) of text. Returns null when cancelled.
Future<String?> askText(
  BuildContext context, {
  required String title,
  required String action,
  String initial = '',
  String? hint,
  int maxLines = 1,
  TextInputType? keyboard,
  bool allowEmpty = false,
  bool secret = false,
}) {
  return showDialog<String>(
    context: context,
    builder: (context) => _TextDialog(title: title, action: action, initial: initial, hint: hint, maxLines: maxLines, keyboard: keyboard, allowEmpty: allowEmpty, secret: secret),
  );
}

class _TextDialog extends StatefulWidget {
  const _TextDialog({required this.title, required this.action, required this.initial, this.hint, this.maxLines = 1, this.keyboard, this.allowEmpty = false, this.secret = false});

  final String title;
  final String action;
  final String initial;
  final String? hint;
  final int maxLines;
  final TextInputType? keyboard;
  final bool allowEmpty;

  /// A password: dots, and the keyboard neither learns it nor corrects it.
  final bool secret;

  @override
  State<_TextDialog> createState() => _TextDialogState();
}

class _TextDialogState extends State<_TextDialog> {
  late final TextEditingController _controller = TextEditingController(text: widget.initial);

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _submit() {
    final text = widget.secret ? _controller.text : _controller.text.trim();
    if (text.isEmpty && !widget.allowEmpty) return;
    Navigator.pop(context, text);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.title),
      content: widget.secret ? PasswordField(controller: _controller, hint: widget.hint, autofocus: true, onSubmitted: _submit) : TextField(
        controller: _controller,
        autofocus: true,
        minLines: 1,
        maxLines: widget.maxLines,
        keyboardType: widget.keyboard ?? (widget.maxLines > 1 ? TextInputType.multiline : TextInputType.text),
        textCapitalization: TextCapitalization.sentences,
        decoration: fieldDecoration(context, hint: widget.hint),
        onSubmitted: widget.maxLines == 1 ? (_) => _submit() : null,
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(onPressed: _submit, child: Text(widget.action)),
      ],
    );
  }
}

/// A password: dots until the eye is tapped, and the keyboard neither learns nor corrects it.
class PasswordField extends StatefulWidget {
  const PasswordField({super.key, required this.controller, this.label, this.hint, this.autofocus = false, this.onSubmitted});

  final TextEditingController controller;
  final String? label;
  final String? hint;
  final bool autofocus;
  final VoidCallback? onSubmitted;

  @override
  State<PasswordField> createState() => _PasswordFieldState();
}

class _PasswordFieldState extends State<PasswordField> {
  bool _shown = false;

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: widget.controller,
      autofocus: widget.autofocus,
      obscureText: !_shown,
      autocorrect: false,
      enableSuggestions: false,
      keyboardType: TextInputType.visiblePassword,
      decoration: fieldDecoration(
        context,
        label: widget.label,
        hint: widget.hint,
        suffix: IconButton(
          tooltip: _shown ? 'Hide' : 'Show',
          icon: Icon(_shown ? Icons.visibility_off_outlined : Icons.visibility_outlined),
          onPressed: () => setState(() => _shown = !_shown),
        ),
      ),
      onSubmitted: widget.onSubmitted == null ? null : (_) => widget.onSubmitted!(),
    );
  }
}

/// Opens a rounded bottom sheet.
Future<T?> openSheet<T>(BuildContext context, WidgetBuilder builder) {
  return showModalBottomSheet<T>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(26))),
    builder: builder,
  );
}

/// A row in a bottom sheet: icon, label, optional detail line.
class SheetOption extends StatelessWidget {
  const SheetOption({super.key, required this.icon, required this.label, this.detail, required this.onTap, this.color});

  final IconData icon;
  final String label;
  final String? detail;
  final VoidCallback onTap;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return ListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 2),
      leading: Container(
        width: 42,
        height: 42,
        decoration: BoxDecoration(color: theme.colorScheme.surfaceContainerLow, borderRadius: BorderRadius.circular(12)),
        child: Icon(icon, color: color ?? theme.colorScheme.onSurface),
      ),
      title: Text(label, style: theme.textTheme.titleMedium?.copyWith(color: color)),
      subtitle: detail == null ? null : Text(detail!, style: theme.textTheme.bodySmall),
      onTap: onTap,
    );
  }
}

/// Initial-letter circle for a person.
class Avatar extends StatelessWidget {
  const Avatar(this.name, {super.key, this.size = 36});

  final String name;
  final double size;

  @override
  Widget build(BuildContext context) {
    final letter = name.trim().isEmpty ? '?' : name.trim().characters.first.toUpperCase();
    return Container(
      width: size,
      height: size,
      alignment: Alignment.center,
      decoration: BoxDecoration(color: Theme.of(context).colorScheme.primaryContainer, shape: BoxShape.circle),
      child: Text(letter, style: TextStyle(fontFamily: titleFont, fontWeight: FontWeight.w800, fontSize: size * 0.45, color: Theme.of(context).colorScheme.onPrimaryContainer)),
    );
  }
}
