import 'package:material_ui/material_ui.dart';

import '../theme.dart';
import '../util/cook_timers.dart';
import '../util/step_times.dart';

/// The cooking timers that are running, one line each, with a countdown and a way to stop them. Nothing when none.
class TimersBar extends StatelessWidget {
  const TimersBar({super.key});

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: CookTimers.instance,
      builder: (context, _) {
        final theme = Theme.of(context);
        final scheme = theme.colorScheme;
        return Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final timer in CookTimers.instance.timers)
              Container(
                margin: const EdgeInsets.fromLTRB(12, 0, 12, 8),
                padding: const EdgeInsets.fromLTRB(16, 4, 6, 4),
                decoration: BoxDecoration(
                  color: timer.done ? Palette.saffron : scheme.primaryContainer,
                  borderRadius: BorderRadius.circular(16),
                ),
                child: Row(
                  children: [
                    Icon(Icons.timer_outlined, color: timer.done ? Palette.onSaffron : scheme.onPrimaryContainer),
                    const SizedBox(width: 10),
                    Text(
                      timer.done ? "Time's up" : clock(timer.left),
                      style: theme.textTheme.titleMedium?.copyWith(
                        color: timer.done ? Palette.onSaffron : scheme.onPrimaryContainer,
                        fontFeatures: const [FontFeature.tabularFigures()],
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        timer.label,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.bodySmall?.copyWith(color: timer.done ? Palette.onSaffron : scheme.onPrimaryContainer),
                      ),
                    ),
                    TextButton(
                      style: TextButton.styleFrom(foregroundColor: timer.done ? Palette.onSaffron : scheme.onPrimaryContainer),
                      onPressed: () => CookTimers.instance.cancel(timer),
                      child: const Text('Stop'),
                    ),
                  ],
                ),
              ),
          ],
        );
      },
    );
  }
}
