import 'package:material_ui/material_ui.dart';

import '../util/cook_timers.dart';
import '../util/step_times.dart';
import 'common.dart';

/// Starts a timer and says so. False when the phone wouldn't.
Future<bool> startTimer(BuildContext context, String label, Duration time) async {
  final (started, note) = await CookTimers.instance.start(label, time);
  if (context.mounted) showMessage(context, note ?? 'Timer set for ${shortTime(time)}. It rings with the app closed too.');
  return started;
}

/// A timer for any time, whether the recipe gives one or not.
Future<void> pickTimer(BuildContext context, String label) async {
  final picked = await openSheet<int>(context, (sheet) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Set a timer', style: Theme.of(sheet).textTheme.headlineSmall),
              const SizedBox(height: 14),
              Wrap(
                spacing: 10,
                runSpacing: 8,
                children: [
                  for (final minutes in const [1, 2, 3, 5, 8, 10, 15, 20, 25, 30, 45, 60, 90, 120])
                    ActionChip(label: Text(shortTime(Duration(minutes: minutes))), onPressed: () => Navigator.pop(sheet, minutes)),
                  ActionChip(
                    avatar: const Icon(Icons.edit_outlined, size: 18),
                    label: const Text('Another time'),
                    onPressed: () => Navigator.pop(sheet, -1),
                  ),
                ],
              ),
            ],
          ),
        ),
      ));
  if (picked == null || !context.mounted) return;
  var minutes = picked;
  if (picked == -1) {
    final typed = await askText(context, title: 'How many minutes?', action: 'Start', hint: '12', keyboard: TextInputType.number);
    if (typed == null || !context.mounted) return;
    minutes = int.tryParse(typed.trim()) ?? 0;
    if (minutes < 1 || minutes > 1440) {
      showMessage(context, 'Type the minutes as a number, like 12.');
      return;
    }
  }
  await startTimer(context, label, Duration(minutes: minutes));
}

/// A Start button for every time written in a step.
class StepTimers extends StatelessWidget {
  const StepTimers({super.key, required this.step, required this.label, this.before = const []});

  /// What goes in front of them.
  final List<Widget> before;

  final String step;
  final String label;

  @override
  Widget build(BuildContext context) {
    final times = timesIn(step);
    if (times.isEmpty && before.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Wrap(
        spacing: 8,
        runSpacing: 6,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          ...before,
          for (final time in times)
            ActionChip(
              avatar: const Icon(Icons.timer_outlined, size: 18),
              label: Text('Start ${shortTime(time.duration)}'),
              onPressed: () => startTimer(context, label, time.duration),
            ),
        ],
      ),
    );
  }
}
