import 'package:material_ui/material_ui.dart';

import '../state/app_state.dart';
import '../util/evening.dart';
import 'common.dart';

/// Turns the reminder the evening before on or off, and picks when.
Future<void> showEvening(BuildContext context) => openSheet<void>(context, (_) => const _EveningSheet());

class _EveningSheet extends StatelessWidget {
  const _EveningSheet();

  Future<void> _on(BuildContext context, int minutes) async {
    final allowed = await EveningReminder.instance.turnOn(minutes, AppScope.read(context).api);
    if (!allowed && context.mounted) {
      Navigator.pop(context);
      showMessage(context, "Your phone doesn't let Dishstash show notifications. Allow them in the phone's settings.");
    }
  }

  Future<void> _pick(BuildContext context, int now) async {
    final picked = await showTimePicker(context: context, initialTime: TimeOfDay(hour: now ~/ 60, minute: now % 60), helpText: 'Remind me at');
    if (picked != null && context.mounted) await _on(context, picked.hour * 60 + picked.minute);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return ListenableBuilder(
      listenable: EveningReminder.instance,
      builder: (context, _) {
        final at = EveningReminder.instance.at;
        return SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Text('The evening before', style: theme.textTheme.headlineSmall),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Text(
                  "A message when something on tomorrow's plan has to be soaked, marinated overnight or taken out of the freezer. On other days you hear nothing.",
                  style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                ),
              ),
              SwitchListTile(
                key: const ValueKey('evening-on'),
                contentPadding: const EdgeInsets.symmetric(horizontal: 20),
                value: at != null,
                onChanged: (on) => on ? _on(context, 19 * 60) : EveningReminder.instance.turnOff(),
                title: const Text('Remind me'),
              ),
              if (at != null)
                ListTile(
                  key: const ValueKey('evening-time'),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 20),
                  title: const Text('At'),
                  trailing: Text(EveningReminder.timeOf(at), style: theme.textTheme.titleLarge),
                  onTap: () => _pick(context, at),
                ),
              const SizedBox(height: 12),
            ],
          ),
        );
      },
    );
  }
}
