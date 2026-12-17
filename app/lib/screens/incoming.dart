import 'package:material_ui/material_ui.dart';

import '../api/api.dart';
import '../state/app_state.dart';
import '../util/format.dart';
import '../widgets/common.dart';
import 'folder_screen.dart';
import 'recipe_screen.dart';

/// An dishstash:// link from an invite page (join/CODE) or a shared recipe page (shared/TOKEN).
class IncomingLink {
  IncomingLink(this.kind, this.code, this.server);

  final String kind;
  final String code;
  final String? server;

  static IncomingLink? parse(String text) {
    final trimmed = text.trim();
    if (!trimmed.startsWith('dishstash://')) return null;
    final uri = Uri.tryParse(trimmed);
    if (uri == null || uri.pathSegments.isEmpty) return null;
    final kind = uri.host;
    if (kind != 'join' && kind != 'shared') return null;
    return IncomingLink(kind, uri.pathSegments.first, uri.queryParameters['server']);
  }
}

/// Handles something shared into the app once someone is signed in.
/// [openGroceries] switches the home screen to a grocery list.
Future<void> handleIncoming(BuildContext context, String text, void Function(int listId) openGroceries) async {
  final state = AppScope.read(context);
  final link = IncomingLink.parse(text);
  try {
    if (link != null) {
      if (link.server != null && Api.normalizeServer(link.server!) != state.server) {
        showMessage(context, "That link is for someone else's Dishstash server, not the one you're signed in to.");
        return;
      }
      if (link.kind == 'join') {
        final result = await state.api.post('/api/invites/${link.code}/accept') as Map;
        if (!context.mounted) return;
        final id = (result['target_id'] as num).toInt();
        if (result['kind'] == 'folder') {
          showMessage(context, 'You joined the shared folder.');
          await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => FolderScreen(folderId: id)));
        } else {
          showMessage(context, 'You joined the shared grocery list.');
          openGroceries(id);
        }
        return;
      }
      final saved = await state.api.post('/api/shared/${link.code}/save') as Map;
      state.recipesChanged();
      if (!context.mounted) return;
      showMessage(context, 'Saved to your recipes.');
      await Navigator.of(context).push(
        MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: (saved['id'] as num).toInt())),
      );
      return;
    }
    final url = firstUrl(text);
    if (url != null) {
      await state.importLink(url);
      if (context.mounted) showMessage(context, 'Saving the recipe…');
      return;
    }
    if (text.trim().length >= 30) {
      await state.importText(text);
      if (context.mounted) showMessage(context, 'Reading the recipe…');
    }
  } catch (e) {
    if (context.mounted) showError(context, e);
  }
}
