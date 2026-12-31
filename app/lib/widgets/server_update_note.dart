import 'package:material_ui/material_ui.dart';

import '../state/app_state.dart';

/// For the admin: there's a newer Dishstash than the server has. The phones follow the server, so it goes first.
class ServerUpdateNote extends StatelessWidget {
  const ServerUpdateNote({super.key});

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    if (!state.showsServerUpdate) return const SizedBox.shrink();
    final theme = Theme.of(context);
    return Container(
      key: const ValueKey('server-update'),
      margin: const EdgeInsets.fromLTRB(16, 4, 16, 8),
      padding: const EdgeInsets.fromLTRB(16, 12, 4, 12),
      decoration: BoxDecoration(color: theme.colorScheme.surfaceContainerLow, borderRadius: BorderRadius.circular(18)),
      child: Row(
        children: [
          Icon(Icons.dns_outlined, color: theme.colorScheme.onSurfaceVariant),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Server update available: ${state.serverUpdate}', style: theme.textTheme.titleSmall),
                Text('Update Dishstash on your server. The phones follow after that.', style: theme.textTheme.bodySmall),
              ],
            ),
          ),
          IconButton(tooltip: 'Dismiss', icon: const Icon(Icons.close), onPressed: state.hideServerUpdate),
        ],
      ),
    );
  }
}
