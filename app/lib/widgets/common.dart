import 'package:material_ui/material_ui.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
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
    return DecoratedBox(
      decoration: BoxDecoration(borderRadius: BorderRadius.circular(22), boxShadow: softShadow(context)),
      child: Material(
        color: scheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(22),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          onLongPress: onLongPress,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    NetImage(recipe.image),
                    Positioned(top: 8, left: 8, child: SourceBadge(kind: recipe.sourceKind, video: recipe.hasVideo)),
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
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 10, 12, 12),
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
                      child: minutes.isEmpty
                          ? null
                          : Row(
                              children: [
                                Icon(Icons.schedule_rounded, size: 14, color: scheme.onSurfaceVariant),
                                const SizedBox(width: 4),
                                Expanded(
                                  child: Text(minutes, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodySmall),
                                ),
                              ],
                            ),
                    ),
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

/// A small white pill on a photo saying where the recipe came from, with a play mark when its video is saved.
class SourceBadge extends StatelessWidget {
  const SourceBadge({super.key, required this.kind, this.video = false});

  final String kind;
  final bool video;

  @override
  Widget build(BuildContext context) {
    final label = kind == 'manual' ? 'Yours' : sourceName(kind);
    return Container(
      padding: const EdgeInsets.fromLTRB(6, 4, 9, 4),
      decoration: BoxDecoration(color: Colors.white.withValues(alpha: 0.92), borderRadius: BorderRadius.circular(20)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(video ? Icons.play_arrow_rounded : sourceIcon(kind), size: 14, color: Palette.inkLight),
          const SizedBox(width: 3),
          Text(label, style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, height: 1.1, color: Palette.inkLight)),
        ],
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
          mainAxisSpacing: 14,
          crossAxisSpacing: 14,
          childAspectRatio: 0.7,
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
}) {
  return showDialog<String>(
    context: context,
    builder: (context) => _TextDialog(title: title, action: action, initial: initial, hint: hint, maxLines: maxLines, keyboard: keyboard, allowEmpty: allowEmpty),
  );
}

class _TextDialog extends StatefulWidget {
  const _TextDialog({required this.title, required this.action, required this.initial, this.hint, this.maxLines = 1, this.keyboard, this.allowEmpty = false});

  final String title;
  final String action;
  final String initial;
  final String? hint;
  final int maxLines;
  final TextInputType? keyboard;
  final bool allowEmpty;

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
    final text = _controller.text.trim();
    if (text.isEmpty && !widget.allowEmpty) return;
    Navigator.pop(context, text);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.title),
      content: TextField(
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
