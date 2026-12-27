import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../native.dart';
import '../state/app_state.dart';
import 'common.dart';

/// Makes an invite link for a shared folder or grocery list and opens the phone's share sheet.
/// [path] is '/api/folders/3' or '/api/lists/5'.
Future<void> shareInvite(BuildContext context, String path, String name, String what) async {
  final api = AppScope.read(context).api;
  try {
    final result = await api.post('$path/invite') as Map;
    await Native.shareText(
      'Join my $what "$name" on Dishstash: ${result['url']}',
      subject: 'Dishstash: $name',
    );
  } catch (e) {
    if (context.mounted) showError(context, e);
  }
}

/// Who a folder or list is shared with. The owner can invite and remove people; anyone else can leave.
/// Returns true when you left.
Future<bool> showPeople(
  BuildContext context, {
  required String path,
  required String name,
  required String what,
  required List<Person> people,
  required bool isOwner,
}) async {
  final me = AppScope.read(context).user?.id;
  final api = AppScope.read(context).api;
  final left = await openSheet<bool>(context, (sheet) {
    final theme = Theme.of(sheet);
    return SafeArea(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 4),
            child: Text('Shared with', style: theme.textTheme.headlineSmall),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
            child: Text('Everyone here can see and add to this $what.', style: theme.textTheme.bodySmall),
          ),
          for (final person in people)
            ListTile(
              contentPadding: const EdgeInsets.symmetric(horizontal: 20),
              leading: Avatar(person.displayName),
              title: Text(person.id == me ? '${person.displayName} (you)' : person.displayName),
              subtitle: Text(person.isOwner ? 'Owner' : '@${person.username}'),
              trailing: !person.isOwner && (isOwner || person.id == me)
                  ? TextButton(
                      onPressed: () async {
                        final leaving = person.id == me;
                        final sure = await confirm(
                          sheet,
                          title: leaving ? 'Leave this $what?' : 'Remove ${person.displayName}?',
                          message: leaving
                              ? "You won't see \"$name\" any more."
                              : '${person.displayName} will no longer see "$name".',
                          action: leaving ? 'Leave' : 'Remove',
                          danger: true,
                        );
                        if (!sure) return;
                        try {
                          await api.delete('$path/members/${person.id}');
                          if (sheet.mounted) Navigator.pop(sheet, leaving);
                        } catch (e) {
                          if (sheet.mounted) showError(sheet, e);
                        }
                      },
                      child: Text(person.id == me ? 'Leave' : 'Remove'),
                    )
                  : null,
            ),
          if (!isOwner)
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 20),
              child: Text('Only the owner can invite people.', style: theme.textTheme.bodySmall),
            )
          else
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 16),
              child: FilledButton.icon(
                style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
                onPressed: () {
                  Navigator.pop(sheet, false);
                  shareInvite(context, path, name, what);
                },
                icon: const Icon(Icons.person_add_alt),
                label: const Text('Invite someone'),
              ),
            ),
        ],
      ),
    );
  });
  return left ?? false;
}
