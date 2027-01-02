import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../screens/video_screen.dart';
import '../state/app_state.dart';
import 'common.dart';

/// Videos stay on the server: without a connection it says so at once, instead of a black screen.
bool canPlay(BuildContext context) {
  if (!AppScope.read(context).kept.offline.value) return true;
  showMessage(context, 'The video needs a connection to your server.');
  return false;
}

/// "See it 0:32" on a step: opens the video at the bit that shows it.
class SeeIt extends StatelessWidget {
  const SeeIt({super.key, required this.recipe, required this.step, required this.text, this.onOpen, this.bright = false});

  final Recipe recipe;

  /// Which step, from 0, and what it says now, with the amounts as shown.
  final int step;
  final String text;

  /// Before the video opens, such as being quiet first.
  final VoidCallback? onOpen;

  /// In full saffron, where it has to stand out.
  final bool bright;

  /// The button, or nothing for a step the video doesn't show.
  static SeeIt? of(Recipe recipe, int step, String text, {VoidCallback? onOpen, bool bright = false}) =>
      recipe.momentOf(step) == null ? null : SeeIt(recipe: recipe, step: step, text: text, onOpen: onOpen, bright: bright);

  static String _clock(Duration time) {
    final seconds = (time.inMilliseconds / 1000 + 0.4).floor();
    return '${seconds ~/ 60}:${(seconds % 60).toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final ground = bright ? scheme.primary : scheme.primaryContainer, ink = bright ? scheme.onPrimary : scheme.onPrimaryContainer;
    final moment = recipe.momentOf(step)!;
    return ActionChip(
      key: ValueKey('see-$step'),
      backgroundColor: ground,
      avatar: Icon(Icons.play_arrow_rounded, size: 20, color: ink),
      label: Text('See it ${_clock(moment.from)}', style: TextStyle(color: ink)),
      onPressed: () {
        if (!canPlay(context)) return;
        onOpen?.call();
        Navigator.of(context).push(MaterialPageRoute<void>(
          builder: (_) => VideoScreen(
            recipeId: recipe.id,
            url: AppScope.read(context).api.imageUrl(recipe.video),
            moment: moment,
            title: 'Step ${step + 1}',
            text: text,
          ),
        ));
      },
    );
  }
}
