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
    // the Home Screen widget's own: dishstash://open/recipe/12, open/plan and open/groceries
    if (kind == 'open') {
      final place = uri.pathSegments.join('/');
      return RegExp(r'^(plan|groceries|recipe/\d{1,12})$').hasMatch(place) ? IncomingLink(kind, place, null) : null;
    }
    if (kind != 'join' && kind != 'shared') return null;
    // only what a code looks like: it becomes part of an address on your server
    final code = uri.pathSegments.first;
    if (!RegExp(r'^[A-Za-z0-9_-]{4,64}$').hasMatch(code)) return null;
    return IncomingLink(kind, code, uri.queryParameters['server']);
  }
}

/// Handles something shared into the app once someone is signed in.
/// [openGroceries] switches the home screen to a grocery list, [openPlan] to the meal plan.
Future<void> handleIncoming(BuildContext context, String text, void Function(int? listId) openGroceries, void Function() openPlan) async {
  final state = AppScope.read(context);
  final link = IncomingLink.parse(text);
  try {
    if (link?.kind == 'open') {
      final place = link!.code;
      if (place.startsWith('recipe/')) {
        await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: int.parse(place.substring(7)))));
      } else {
        place == 'plan' ? openPlan() : openGroceries(null);
      }
      return;
    }
    if (link != null) {
      if (link.server != null && Api.normalizeServer(link.server!) != state.server) {
        showMessage(context, "That link is for someone else's Dishstash server, not the one you're signed in to.");
        return;
      }
      if (link.kind == 'join') {
        // any web page can open such a link, so it's asked first
        final invite = await state.api.get('/api/invites/${link.code}') as Map;
        if (!context.mounted) return;
        final join = await confirm(
          context,
          title: 'Join ${invite['name']}?',
          message: '${invite['inviter']} shares this ${invite['kind'] == 'folder' ? 'recipe folder' : 'grocery list'} with you.',
          action: 'Join',
        );
        if (!join) return;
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
      final shared = await state.api.get('/api/shared/${link.code}') as Map;
      if (!context.mounted) return;
      final save = await confirm(
        context,
        title: 'Save this recipe?',
        message: '"${shared['title']}", shared by ${shared['shared_by']}. You get your own copy.',
        action: 'Save',
      );
      if (!save) return;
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
