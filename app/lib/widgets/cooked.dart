import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/format.dart';
import 'common.dart';

const _words = ['Tap a star', 'Not again', 'Could be better', 'Good', 'Very good', 'The best'];

/// Five stars. With [onPick] they can be tapped; the same one again takes them away.
class Stars extends StatelessWidget {
  const Stars({super.key, required this.value, this.onPick, this.size = 18});

  final int? value;
  final ValueChanged<int?>? onPick;
  final double size;

  @override
  Widget build(BuildContext context) {
    final off = Theme.of(context).colorScheme.onSurfaceVariant.withValues(alpha: 0.55);
    Icon star(int n) => Icon(n <= (value ?? 0) ? Icons.star_rounded : Icons.star_outline_rounded, size: size, color: n <= (value ?? 0) ? Palette.saffron : off);
    if (onPick == null) {
      return Semantics(label: '$value of 5 stars', excludeSemantics: true, child: Row(mainAxisSize: MainAxisSize.min, children: [for (var n = 1; n <= 5; n++) star(n)]));
    }
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        for (var n = 1; n <= 5; n++)
          IconButton(
            key: ValueKey('star-$n'),
            padding: const EdgeInsets.all(6),
            tooltip: '$n ${n == 1 ? 'star' : 'stars'}: ${_words[n].toLowerCase()}',
            onPressed: () => onPick!(n == value ? null : n),
            icon: star(n),
          ),
      ],
    );
  }
}

/// How it turned out one time: stars and a photo. [fresh] right after cooking. [onMarks] gets the recipe's new marks.
Future<void> showCook(BuildContext context, {required int recipeId, required Cook cook, required ValueChanged<Map<String, dynamic>> onMarks, bool fresh = false}) =>
    openSheet<void>(context, (_) => _CookSheet(recipeId: recipeId, cook: cook, onMarks: onMarks, fresh: fresh));

class _CookSheet extends StatefulWidget {
  const _CookSheet({required this.recipeId, required this.cook, required this.onMarks, required this.fresh});

  final int recipeId;
  final Cook cook;
  final ValueChanged<Map<String, dynamic>> onMarks;
  final bool fresh;

  @override
  State<_CookSheet> createState() => _CookSheetState();
}

class _CookSheetState extends State<_CookSheet> {
  late Cook _cook = widget.cook;
  bool _busy = false;

  String get _path => '/api/recipes/${widget.recipeId}/cooked/${widget.cook.id}';

  Future<bool> _save(Future<dynamic> Function(Api api) ask) async {
    setState(() => _busy = true);
    try {
      final marks = Map<String, dynamic>.from(await ask(AppScope.read(context).api) as Map);
      widget.onMarks(marks);
      if (mounted) setState(() => _cook = Cook.list(marks['cooks']).where((c) => c.id == _cook.id).firstOrNull ?? _cook);
      return true;
    } catch (e) {
      if (mounted) showError(context, e);
      return false;
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _rate(int? stars) async {
    final before = _cook;
    setState(() => _cook = Cook(before.id, before.at, stars, before.photo));
    if (!await _save((api) => api.put(_path, {'stars': stars})) && mounted) setState(() => _cook = before);
  }

  Future<void> _photo(ImageSource from) async {
    try {
      final shot = await ImagePicker().pickImage(source: from, maxWidth: 2000, imageQuality: 88);
      if (shot == null || !mounted) return;
      final file = UploadFile(await shot.readAsBytes(), shot.name);
      await _save((api) => api.upload('$_path/image', 'file', [file]));
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _remove() async {
    if (!widget.fresh) {
      final sure = await confirm(context,
          title: 'Remove this time?', message: 'It no longer counts as cooked. Its stars and photo go too.', action: 'Remove', danger: true);
      if (!sure || !mounted) return;
    }
    if (await _save((api) => api.delete(_path)) && mounted) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(widget.fresh ? 'How was it?' : dayLabel(widget.cook.at), style: theme.textTheme.headlineSmall),
            const SizedBox(height: 10),
            Stars(value: _cook.stars, onPick: _busy ? (_) {} : _rate, size: 40),
            Text(_words[_cook.stars ?? 0], style: theme.textTheme.titleMedium),
            const SizedBox(height: 16),
            if (_cook.photo != null) ...[
              ClipRRect(
                borderRadius: BorderRadius.circular(20),
                child: SizedBox(height: 220, width: double.infinity, child: NetImage(_cook.photo)),
              ),
              const SizedBox(height: 12),
            ],
            Row(
              children: [
                Expanded(
                  child: FilledButton.tonalIcon(
                    key: const ValueKey('take-photo'),
                    onPressed: _busy ? null : () => _photo(ImageSource.camera),
                    icon: const Icon(Icons.photo_camera_outlined),
                    label: const Text('Take a photo'),
                  ),
                ),
                const SizedBox(width: 10),
                IconButton.filledTonal(
                  tooltip: 'From your photos',
                  onPressed: _busy ? null : () => _photo(ImageSource.gallery),
                  icon: const Icon(Icons.photo_library_outlined),
                ),
                if (_cook.photo != null)
                  IconButton(
                    tooltip: 'Remove the photo',
                    onPressed: _busy ? null : () => _save((api) => api.delete('$_path/image')),
                    icon: const Icon(Icons.hide_image_outlined),
                  ),
              ],
            ),
            SizedBox(height: 20, child: _busy ? const Center(child: LinearProgressIndicator()) : null),
            Row(
              children: [
                TextButton(onPressed: _busy ? null : _remove, child: Text(widget.fresh ? "I didn't cook it" : 'Remove this time')),
                const Spacer(),
                FilledButton(onPressed: () => Navigator.pop(context), child: const Text('Done')),
              ],
            ),
            const SizedBox(height: 6),
            Text('Only you see your stars and photos.', style: theme.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

/// Every time it was cooked, the newest first.
class CookTimes extends StatelessWidget {
  const CookTimes({super.key, required this.cooks, required this.onOpen});

  final List<Cook> cooks;
  final ValueChanged<Cook> onOpen;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('When you cooked it', style: theme.textTheme.titleLarge),
        const SizedBox(height: 10),
        for (final cook in cooks)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Material(
              color: theme.colorScheme.surfaceContainerLow,
              borderRadius: BorderRadius.circular(18),
              clipBehavior: Clip.antiAlias,
              child: InkWell(
                onTap: () => onOpen(cook),
                child: Padding(
                  padding: const EdgeInsets.all(8),
                  child: Row(
                    children: [
                      ClipRRect(
                        borderRadius: BorderRadius.circular(12),
                        child: SizedBox(
                          width: 60,
                          height: 60,
                          child: cook.photo != null
                              ? NetImage(cook.photo)
                              : ColoredBox(color: theme.colorScheme.surface, child: Icon(Icons.photo_camera_outlined, color: theme.colorScheme.onSurfaceVariant)),
                        ),
                      ),
                      const SizedBox(width: 14),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('${dayLabel(cook.at)} ${cook.at.year}', style: theme.textTheme.titleMedium),
                            const SizedBox(height: 3),
                            if (cook.stars != null) Stars(value: cook.stars) else Text('No stars yet', style: theme.textTheme.bodySmall),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
      ],
    );
  }
}
