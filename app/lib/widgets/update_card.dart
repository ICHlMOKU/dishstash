import 'package:material_ui/material_ui.dart';

import '../screens/updates_screen.dart';
import '../util/app_update.dart';

/// "Dishstash 1.41.0 is ready", when the server has a newer version than this app. Nothing when it hasn't. On the first page it can
/// be put away; under Updates ([always]) it's there until it's installed.
class UpdateCard extends StatelessWidget {
  UpdateCard({super.key, this.always = false, AppUpdate? update}) : update = update ?? AppUpdate.instance;

  final bool always;
  final AppUpdate update;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: update,
      builder: (context, _) {
        if (update.version.isEmpty || (update.hidden && !always)) return const SizedBox.shrink();
        final theme = Theme.of(context);
        final small = theme.textTheme.bodySmall;
        final busy = update.step == UpdateStep.loading || update.step == UpdateStep.installing;
        return Card(
          key: const ValueKey('update-card'),
          margin: const EdgeInsets.fromLTRB(16, 4, 16, 8),
          color: theme.colorScheme.primaryContainer,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
            child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('Dishstash ${update.version} is ready', style: theme.textTheme.titleMedium),
              const SizedBox(height: 4),
              Text(
                switch (update.step) {
                  UpdateStep.loading => 'Downloading… ${(update.progress * 100).round()}%',
                  UpdateStep.installing => 'Installing. Dishstash closes for a moment; then open it again.',
                  UpdateStep.allow => 'Android asks this once: on the next page, switch on "Allow from this source" for Dishstash, and come back.',
                  _ => update.downloaded ? "It's downloaded and only has to be installed. You have ${update.current}." : 'Your server has it already. You have ${update.current}.',
                },
                style: small,
              ),
              if (update.problem.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(update.problem, style: small?.copyWith(color: theme.colorScheme.error, fontWeight: FontWeight.w600)),
                ),
              if (busy) ...[
                const SizedBox(height: 12),
                LinearProgressIndicator(value: update.step == UpdateStep.loading && update.progress > 0 ? update.progress : null),
                const SizedBox(height: 8),
              ] else ...[
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  children: [
                    FilledButton(
                      key: const ValueKey('update-now'),
                      onPressed: update.start,
                      child: Text(update.step == UpdateStep.allow ? 'Open that page' : update.downloaded ? 'Install' : 'Update'),
                    ),
                    if (!always) ...[
                      TextButton(onPressed: update.hide, child: const Text('Not now')),
                      TextButton(
                        key: const ValueKey('update-options'),
                        onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const UpdatesScreen())),
                        child: const Text('Options'),
                      ),
                    ],
                  ],
                ),
              ],
            ],
          ),
          ),
        );
      },
    );
  }
}
