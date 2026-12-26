import 'package:material_ui/material_ui.dart';

import '../util/kept.dart';

/// Says that the server can't be reached and what's on screen is the phone's own copy. Nothing while it can.
class OfflineBar extends StatelessWidget {
  const OfflineBar({super.key, required this.kept});

  final Kept kept;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Listenable.merge([kept.offline, kept.waiting]),
      builder: (context, _) {
        if (!kept.offline.value) return const SizedBox.shrink();
        final theme = Theme.of(context);
        final waiting = kept.waiting.value;
        return Container(
          key: const ValueKey('offline-bar'),
          width: double.infinity,
          margin: const EdgeInsets.fromLTRB(12, 0, 12, 8),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
          decoration: BoxDecoration(color: theme.colorScheme.surfaceContainerLow, borderRadius: BorderRadius.circular(16)),
          child: Row(
            children: [
              Icon(Icons.cloud_off_outlined, size: 20, color: theme.colorScheme.onSurfaceVariant),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  waiting == 0
                      ? "No connection. You're seeing the copy on this phone."
                      : 'No connection. ${waiting == 1 ? '1 tick' : '$waiting ticks'} will be sent when you\'re back online.',
                  style: theme.textTheme.bodySmall,
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
