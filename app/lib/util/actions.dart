/// What a request that changed something did, in plain words, for the phone's log.
///
/// Every change that worked is one line in the phone's log (a change that failed is already there as a warning,
/// with the server's reason). Of what is only read, opening a recipe or a folder is logged. What was sent never is: it can
/// hold passwords and keys.
library;

final List<(String, RegExp, String)> _actions = [
  for (final (method, pattern, words) in const [
    ('POST', r'/api/auth/login', 'Signed in'),
    ('POST', r'/api/auth/logout', 'Signed out'),
    ('POST', r'/api/auth/setup', "Set up the server's first account"),
    ('POST', r'/api/auth/register', 'Made an account with an invite'),
    ('PUT', r'/api/me', 'Changed my name'),
    ('PUT', r'/api/me/password', 'Changed my password'),
    ('PUT', r'/api/me/settings', ''),
    ('DELETE', r'/api/me/sessions/(\d+)', 'Signed out one of my other phones'),
    ('DELETE', r'/api/me/sessions', 'Signed out all my other phones'),
    ('POST', r'/api/me/export', 'Asked for an export of my recipes (opens in the browser)'),
    ('POST', r'/api/me/import', 'Opened the page to import recipes (in the browser)'),
    ('POST', r'/api/backups', 'Backed up the server now'),
    ('POST', r'/api/backups/([\w.-]+)/restore', 'Restored the server from backup {0}'),
    ('POST', r'/api/backups/([\w.-]+)/download', 'Asked to download backup {0} (opens in the browser)'),
    ('POST', r'/api/backups/upload', 'Opened the page to restore the server from a file (in the browser)'),
    ('POST', r'/api/imports', 'Started importing a recipe'),
    ('POST', r'/api/imports/photos', 'Started importing a recipe from photos'),
    ('DELETE', r'/api/imports/([\w-]+)', ''),
    ('POST', r'/api/recipes', 'Wrote a new recipe'),
    ('PUT', r'/api/recipes/(\d+)', 'Edited recipe {0}'),
    ('DELETE', r'/api/recipes/(\d+)', 'Deleted recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/fill', 'Pasted a recipe into recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/fill/photos', 'Put screenshots of a recipe into recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/image', 'Changed the photo of recipe {0}'),
    ('DELETE', r'/api/recipes/(\d+)/image', 'Removed the photo of recipe {0}'),
    ('DELETE', r'/api/recipes/(\d+)/video', 'Removed the video of recipe {0}'),
    ('POST', r'/api/offline', ''), // fetching the phone's own copy
    ('POST', r'/api/recipes/(\d+)/speech', ''), // each step read aloud
    ('POST', r'/api/recipes/(\d+)/video/played', ''), // the video screen writes its own line
    ('POST', r'/api/recipes/cookable', "Looked for recipes to cook with what's at home"),
    ('PUT', r'/api/recipes/(\d+)/category', 'Changed the category of recipe {0}'),
    ('PUT', r'/api/recipes/(\d+)/diets', 'Changed the diets of recipe {0}'),
    ('PUT', r'/api/recipes/(\d+)/mark', 'Changed the favourite or note on recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/cooked', 'Cooked recipe {0}'),
    ('DELETE', r'/api/recipes/(\d+)/cooked', 'Took back cooking recipe {0}'),
    ('PUT', r'/api/recipes/(\d+)/cooked/(\d+)', 'Gave stars to recipe {0}'),
    ('DELETE', r'/api/recipes/(\d+)/cooked/(\d+)', 'Removed a time you cooked recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/cooked/(\d+)/image', 'Added your own photo of recipe {0}'),
    ('DELETE', r'/api/recipes/(\d+)/cooked/(\d+)/image', 'Removed your own photo of recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/print', 'Printed recipe {0}'),
    ('PUT', r'/api/me/food', 'Changed the food you have at home'),
    ('PUT', r'/api/me/target', 'Changed your target for a day'),
    ('POST', r'/api/recipes/(\d+)/translate', 'Read recipe {0} in another language'),
    ('POST', r'/api/recipes/(\d+)/nutrition', 'Asked for nutrition for recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/moments', 'Asked for the steps of recipe {0} in its video'),
    ('POST', r'/api/recipes/(\d+)/subtitles', 'Asked for subtitles in the video of recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/ask', 'Asked a question about recipe {0}'),
    ('PUT', r'/api/me/pantry', 'Changed what is always at home'),
    ('POST', r'/api/recipes/(\d+)/cheaper', 'Asked for cheaper swaps for recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/cheaper/apply', 'Applied cheaper swaps to recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/copy', 'Saved a copy of recipe {0}'),
    ('POST', r'/api/recipes/(\d+)/share', 'Made a share link for recipe {0}'),
    ('DELETE', r'/api/recipes/(\d+)/share', 'Turned off the share link of recipe {0}'),
    ('POST', r'/api/shared/([\w-]+)/save', 'Saved a shared recipe'),
    ('POST', r'/api/folders', 'Made a folder'),
    ('PUT', r'/api/folders/(\d+)', 'Renamed folder {0}'),
    ('DELETE', r'/api/folders/(\d+)', 'Deleted folder {0}'),
    ('POST', r'/api/folders/(\d+)/recipes', 'Added recipes to folder {0}'),
    ('DELETE', r'/api/folders/(\d+)/recipes/(\d+)', 'Took recipe {1} out of folder {0}'),
    ('POST', r'/api/folders/(\d+)/invite', 'Made an invite link for folder {0}'),
    ('DELETE', r'/api/folders/(\d+)/members/(\d+)', 'Removed person {1} from folder {0}'),
    ('POST', r'/api/invites/([\w-]+)/accept', 'Joined with an invite link'),
    ('POST', r'/api/lists', 'Made a grocery list'),
    ('PUT', r'/api/lists/(\d+)', 'Renamed grocery list {0}'),
    ('DELETE', r'/api/lists/(\d+)', 'Deleted grocery list {0}'),
    ('POST', r'/api/lists/(\d+)/items', 'Added an item to grocery list {0}'),
    ('PUT', r'/api/lists/(\d+)/items/(\d+)', 'Changed an item on grocery list {0}'),
    ('DELETE', r'/api/lists/(\d+)/items/(\d+)', 'Deleted an item from grocery list {0}'),
    ('POST', r'/api/lists/(\d+)/recipes', 'Added ingredients to grocery list {0}'),
    ('POST', r'/api/lists/(\d+)/clear', 'Cleared the ticked items on grocery list {0}'),
    ('POST', r'/api/lists/(\d+)/invite', 'Made an invite link for grocery list {0}'),
    ('DELETE', r'/api/lists/(\d+)/members/(\d+)', 'Removed person {1} from grocery list {0}'),
    ('POST', r'/api/plan', 'Added a meal to the plan'),
    ('PUT', r'/api/plan/(\d+)', 'Moved or changed meal {0} in the plan'),
    ('DELETE', r'/api/plan/(\d+)', 'Took meal {0} off the plan'),
    ('POST', r'/api/plan/ideas', 'Asked for ideas for the week'),
    ('POST', r'/api/plan/many', 'Put a week of ideas on the plan'),
    ('POST', r'/api/plan/to-list', "Added the plan's ingredients to a grocery list"),
    ('POST', r'/api/users', 'Added a person'),
    ('PUT', r'/api/users/(\d+)/password', 'Set a new password for person {0}'),
    ('PUT', r'/api/users/(\d+)/limits', 'Changed the limits and AI switch for person {0}'),
    ('DELETE', r'/api/users/(\d+)', 'Deleted person {0}'),
    ('PUT', r'/api/settings', 'Changed listening to videos'),
    ('POST', r'/api/settings/test-ai', 'Tested an Ollama address'),
    ('POST', r'/api/settings/instagram-cookies', 'Uploaded an Instagram sign-in file'),
    ('DELETE', r'/api/settings/instagram-cookies', 'Removed the Instagram sign-in file'),
    ('POST', r'/api/settings/login/(\w+)', 'Signed the server in to {0}'),
    ('DELETE', r'/api/settings/login/(\w+)', 'Signed the server out of {0}'),
    ('PUT', r'/api/settings/logins-shared', 'Changed whether others may use my Instagram, TikTok and Facebook sign-ins'),
    ('POST', r'/api/settings/ai/(\w+)/test', 'Tested {0}: working, saved and switched on'),
    ('PUT', r'/api/settings/ai/(\w+)', 'Changed {0} (switch or model)'),
    ('DELETE', r'/api/settings/ai/(\w+)', "Removed {0}'s key or address"),
    ('PUT', r'/api/settings/ai-order', 'Changed the order of the AIs'),
    ('PUT', r'/api/settings/ai-source', "Chose whose AI reads my recipes (the server's or my own keys)"),
    ('POST', r'/api/storage/test', 'Connected cloud storage (test file written, read back and deleted)'),
    ('PUT', r'/api/storage', 'Changed cloud storage (switch or limit)'),
    ('POST', r'/api/storage/move', 'Started moving videos and photos'),
    ('DELETE', r'/api/storage', 'Disconnected cloud storage'),
  ])
    (method, RegExp('^$pattern/?\$'), words),
];

const _names = {'ollama': 'Ollama', 'gemini': 'Google Gemini', 'claude': 'Claude', 'openai': 'ChatGPT',
  'instagram': 'Instagram', 'tiktok': 'TikTok', 'facebook': 'Facebook'};

/// [what] is "POST /api/recipes/7"; null for reading, and for changes logged another way.
String? describeAction(String what) {
  final space = what.indexOf(' ');
  if (space < 0) return null;
  final method = what.substring(0, space);
  final path = what.substring(space + 1).split('?').first;
  if (method == 'GET' || !path.startsWith('/api/')) return null;
  for (final (wanted, pattern, words) in _actions) {
    if (wanted != method) continue;
    final found = pattern.firstMatch(path);
    if (found == null) continue;
    if (words.isEmpty) return null; // logged another way
    var text = words;
    for (var i = 0; i < found.groupCount; i++) {
      final value = found.group(i + 1) ?? '';
      text = text.replaceAll('{$i}', _names[value] ?? value);
    }
    return text;
  }
  return '$method $path';
}

/// The names of recipes, folders and lists this phone has seen, so the log says which one and not only its number.
final Map<String, String> _known = {};

/// Someone else may use this phone next.
void forgetNames() => _known.clear();

/// Takes the names out of what the server sent for [path].
void rememberNames(String path, dynamic data) {
  final kind = path.startsWith('/api/lists') ? 'grocery list' : path.startsWith('/api/folders') ? 'folder' : 'recipe';
  if (kind == 'recipe' && !path.startsWith('/api/recipes') && !path.startsWith('/api/offline')) return;
  void take(dynamic item, String kind) {
    if (item is! Map || item['id'] is! num) return;
    final name = item[kind == 'recipe' ? 'title' : 'name'];
    if (name is String && name.isNotEmpty) _known['$kind ${item['id']}'] = name.length > 60 ? '${name.substring(0, 60)}…' : name;
  }

  if (data is List) {
    for (final item in data) {
      take(item, kind);
    }
  } else if (data is Map) {
    take(data, kind);
    if (data['recipes'] is List) {
      for (final item in data['recipes'] as List) {
        take(item, 'recipe');
      }
    }
  }
}

/// "Edited recipe 7" → "Edited recipe 7 \"Garlic noodles\"".
String withNames(String text) => text.replaceAllMapped(RegExp(r'(recipe|folder|grocery list) \d+'), (found) {
      final name = _known[found[0]];
      return name == null ? found[0]! : '${found[0]} "$name"';
    });

/// Opening a recipe or a folder, for the log. Lists that refresh by themselves would fill it, so they aren't here.
String? describeRead(String what) {
  final path = what.split('?').first;
  final recipe = RegExp(r'^GET /api/recipes/(\d+)$').firstMatch(path);
  if (recipe != null) return 'Opened recipe ${recipe[1]}';
  final folder = RegExp(r'^GET /api/folders/(\d+)$').firstMatch(path);
  if (folder != null) return 'Opened folder ${folder[1]}';
  return null;
}
