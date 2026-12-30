/// The phone's own copy of your recipes, folders and grocery lists, for when there is no internet or the server is
/// off. The app asks the server first, always; only when it can't be reached does it answer from here. Ticks made
/// on a grocery list meanwhile wait here and are sent when the server is back.
///
/// Kept in the app's private folder on the phone, and wiped on signing out.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';

import 'app_log.dart';

/// What came of sending a waiting tick.
enum TickSent {
  /// The server has it, or it has nothing left to tick: the item is gone, or was changed into another.
  done,

  /// No connection, or signed out: it goes when that's back.
  noConnection,

  /// The server answered that it can't now: it is asked again after a pause.
  later,
}

class Kept {
  /// The time, which tests move by hand.
  static DateTime Function() now = DateTime.now;

  /// Where the files go. Null (tests, or a phone that wouldn't say): kept in memory only.
  Directory? directory;

  /// True while the server can't be reached.
  final ValueNotifier<bool> offline = ValueNotifier(false);

  /// How many ticks are waiting to be sent.
  final ValueNotifier<int> waiting = ValueNotifier(0);

  Map<String, dynamic> _answers = {};
  Map<String, dynamic> _recipes = {};
  Map<String, dynamic> _tags = {};
  List<Map<String, dynamic>> _ticks = [];
  DateTime? _failedAt;
  Timer? _saving;

  /// Goes up when everything is wiped, so nothing that was still under way is written afterwards.
  int times = 0;
  Future<void> _writing = Future<void>.value();
  final Set<String> _changed = {};

  static final _keep = RegExp(r'^/api/(recipes|lists|lists/\d+|folders|folders/\d+)$');
  static final _recipe = RegExp(r'^/api/recipes/(\d+)$');
  static final _list = RegExp(r'^/api/lists/(\d+)$');

  // the server -------------------------------------------------------------------------------------------------------

  /// The server answered.
  void reached() {
    _failedAt = null;
    if (offline.value) {
      AppLog.info('The server is back', source: 'network');
      offline.value = false;
    }
  }

  /// The server couldn't be reached.
  void failed() {
    _failedAt = now();
    if (!offline.value && _answers.isNotEmpty) {
      AppLog.info('No connection to the server: showing the copy on this phone', source: 'network');
      offline.value = true;
    }
  }

  /// It failed moments ago, so asking again now would only make the person wait.
  bool get justFailed => _failedAt != null && now().difference(_failedAt!) < const Duration(seconds: 6);

  /// A week of the meal plan is kept by the day it starts.
  static String? _week(String path, Map<String, String>? query) =>
      path == '/api/plan' && query?['days'] == '7' ? '$path?start=${query?['start']}' : null;

  static const _weeks = 4;

  // answers ----------------------------------------------------------------------------------------------------------

  static bool _plain(Map<String, String>? query) =>
      (query?['q'] ?? '').isEmpty && const ['', 'new'].contains(query?['sort'] ?? '') && (query?['scope'] ?? '').isEmpty;

  /// Keeps what the server said, when it's something to keep.
  void remember(String path, Map<String, String>? query, dynamic data) {
    final recipe = _recipe.firstMatch(path)?.group(1);
    if (recipe != null && data is Map) {
      _recipes[recipe] = data;
      _save('recipes');
    } else if (_week(path, query) case final week? when data is Map) {
      _answers[week] = data;
      final weeks = _answers.keys.where((key) => key.startsWith('/api/plan?')).toList()..sort();
      if (weeks.length > _weeks) {
        weeks.where((key) => key != week).take(weeks.length - _weeks).toList().forEach(_answers.remove);
      }
      _save('answers');
    } else if (_keep.hasMatch(path) && _plain(query)) {
      if (_list.hasMatch(path) && data is Map) _putTicksOn(path, data);
      _answers[path] = data;
      _save('answers');
    }
  }

  /// What this phone can answer itself, or null.
  dynamic answer(String path, Map<String, String>? query) {
    final recipe = _recipe.firstMatch(path)?.group(1);
    if (recipe != null) return _recipes[recipe];
    if (_week(path, query) case final week?) return _answers[week];
    if (path == '/api/recipes' && !_plain(query)) return _search(query?['q'] ?? '', query?['sort'] ?? 'new');
    return _keep.hasMatch(path) ? _answers[path] : null;
  }

  List<dynamic>? _search(String q, String sort) {
    final all = _answers['/api/recipes'];
    if (all is! List) return null;
    final terms = q.toLowerCase().split(RegExp(r'\s+')).where((t) => t.isNotEmpty).toList();
    final found = all.whereType<Map>().where((summary) {
      if (terms.isEmpty) return true;
      final full = _recipes['${summary['id']}'];
      final text = [
        summary['title'],
        if (full is Map) ...[full['description'], full['author'], ...((full['ingredients'] as List?) ?? const []).map((i) => i is Map ? i['text'] : '')],
      ].join(' ').toLowerCase();
      return terms.every(text.contains);
    }).toList();
    num minutes(Map r) => (r['total_minutes'] as num?) ?? 1 << 30;
    int compare(Map a, Map b) => switch (sort) {
          'old' => '${a['created_at']}'.compareTo('${b['created_at']}'),
          'az' => '${a['title']}'.toLowerCase().compareTo('${b['title']}'.toLowerCase()),
          'quick' => minutes(a).compareTo(minutes(b)),
          'cooked' => ((b['cooked'] as num?) ?? 0).compareTo((a['cooked'] as num?) ?? 0),
          _ => 0,
        };
    if (sort != 'new') found.sort(compare);
    return found;
  }

  // the recipes nobody opened yet ------------------------------------------------------------------------------------

  /// From the server's list of recipes and tags: the ones this phone doesn't have, or has an older copy of.
  /// Recipes that are gone are dropped.
  List<int> missing(List<dynamic> index) {
    final now = {for (final r in index.whereType<Map>()) '${r['id']}': '${r['tag']}'};
    final gone = _recipes.keys.where((id) => !now.containsKey(id)).toList();
    for (final id in gone) {
      _recipes.remove(id);
      _tags.remove(id);
    }
    if (gone.isNotEmpty) _save('recipes');
    return [
      for (final MapEntry(key: id, value: tag) in now.entries)
        if (_tags[id] != tag || !_recipes.containsKey(id)) int.parse(id),
    ];
  }

  void keepRecipes(List<dynamic> recipes) {
    for (final r in recipes.whereType<Map>()) {
      _recipes['${r['id']}'] = r;
      _tags['${r['id']}'] = '${r['tag']}';
    }
    _save('recipes');
  }

  int get recipeCount => _recipes.length;

  // ticks ------------------------------------------------------------------------------------------------------------

  /// A tick made while the server couldn't be reached: shown here now, sent later. The last one for an item counts.
  /// [uid] and [name] say which item it was: its number can have gone to another one by the time it's sent.
  void tick(int list, int item, bool checked, {String uid = '', String name = ''}) {
    _ticks.removeWhere((t) => t['list'] == list && t['item'] == item);
    _ticks.add({'list': list, 'item': item, 'checked': checked, if (uid.isNotEmpty) 'uid': uid, if (name.isNotEmpty) 'was': name});
    final kept = _answers['/api/lists/$list'];
    if (kept is Map) _putTicksOn('/api/lists/$list', kept);
    waiting.value = _ticks.length;
    _save('ticks');
    _save('answers');
  }

  /// This item is ticked with a connection: what still waited for it is older.
  void ticked(int list, int item) {
    final before = _ticks.length;
    _ticks.removeWhere((t) => t['list'] == list && t['item'] == item);
    if (_ticks.length == before) return;
    waiting.value = _ticks.length;
    _save('ticks');
  }

  /// Whether this is the item that was ticked, not another one with its number.
  static bool _isIt(Map tick, Map item) =>
      item['id'] == tick['item'] &&
      (tick['uid'] == null || item['uid'] == null || item['uid'] == tick['uid']) &&
      (tick['was'] == null || item['name'] == tick['was']);

  void _putTicksOn(String path, Map data) {
    final list = int.parse(_list.firstMatch(path)!.group(1)!);
    for (final t in _ticks.where((t) => t['list'] == list)) {
      for (final item in ((data['items'] as List?) ?? const []).whereType<Map>()) {
        if (_isIt(t, item)) item['checked'] = t['checked'];
      }
    }
  }

  bool _sending = false;
  int _refusals = 0;
  DateTime? _notBefore;
  Timer? _again;

  /// How long the server said to wait, when it did.
  Duration pause = Duration.zero;

  static const _firstPause = Duration(seconds: 15), _longestPause = Duration(minutes: 5);

  /// Sends the waiting ticks with [send], oldest first. The first one that can't be sent stops it and the rest wait, for a
  /// connection or, when the server is there but in trouble, for longer and longer.
  Future<void> sendTicks(Future<TickSent> Function(Map<String, dynamic> tick) send) async {
    if (_sending || _ticks.isEmpty || (_notBefore?.isAfter(now()) ?? false)) return;
    _sending = true;
    _again?.cancel();
    final mine = times;
    var sent = 0;
    try {
      while (_ticks.isNotEmpty) {
        final t = _ticks.first;
        pause = Duration.zero;
        final went = await send(t);
        if (mine != times) return; // signed out meanwhile
        if (went == TickSent.noConnection) break;
        if (went == TickSent.later) {
          var wait = _firstPause * (1 << _refusals.clamp(0, 5));
          if (wait > _longestPause) wait = _longestPause;
          if (pause > wait) wait = pause;
          _refusals++;
          _notBefore = now().add(wait);
          _again = Timer(wait, () => sendTicks(send));
          break;
        }
        _refusals = 0;
        _notBefore = null;
        _ticks.remove(t); // not removeAt(0): the same item may have been ticked again meanwhile
        sent++;
        waiting.value = _ticks.length;
        _save('ticks');
      }
    } finally {
      _sending = false;
    }
    if (sent > 0) AppLog.info('Sent $sent grocery tick${sent == 1 ? '' : 's'} made without a connection');
  }

  // files ------------------------------------------------------------------------------------------------------------

  File? _file(String name) => directory == null ? null : File('${directory!.path}/$name.json');

  Future<void> load() async {
    if (directory == null) return;
    Future<dynamic> read(String name) async {
      final file = _file(name)!;
      try {
        return await file.exists() ? jsonDecode(await file.readAsString()) : null;
      } on Exception catch (e) {
        AppLog.warning("The saved copy ($name) couldn't be read: $e");
        return null;
      }
    }

    final answers = await read('answers'), recipes = await read('recipes'), ticks = await read('ticks');
    if (answers is Map) _answers = Map<String, dynamic>.from(answers);
    if (recipes is Map && recipes['recipes'] is Map && recipes['tags'] is Map) {
      _recipes = Map<String, dynamic>.from(recipes['recipes'] as Map);
      _tags = Map<String, dynamic>.from(recipes['tags'] as Map);
    }
    if (ticks is List) _ticks = ticks.whereType<Map>().map((t) => Map<String, dynamic>.from(t)).toList();
    _nameOldTicks();
    waiting.value = _ticks.length;
  }

  /// Ticks of a version that kept only the item's number: the copy they were made on says what it was called. One that isn't
  /// on it can't be told from another item any more, so it goes.
  void _nameOldTicks() {
    _ticks.removeWhere((t) {
      if (t['was'] != null || t['uid'] != null) return false;
      final items = (_answers['/api/lists/${t['list']}'] as Map?)?['items'] as List? ?? const [];
      final item = items.whereType<Map>().where((item) => item['id'] == t['item']).firstOrNull;
      if (item == null) return true;
      t['was'] = '${item['name']}';
      return false;
    });
  }

  void _save(String name) {
    if (directory == null) return;
    _changed.add(name);
    _saving ??= Timer(const Duration(milliseconds: 400), () {
      _saving = null;
      _writing = _writing.then((_) => _write()); // one after the other: two at once would write through each other
    });
  }

  Future<void> _write() async {
    final names = _changed.toList();
    _changed.clear();
    final now = times;
    for (final name in names) {
      final file = _file(name);
      if (file == null || now != times) return;
      final data = switch (name) {
        'answers' => _answers,
        'recipes' => {'recipes': _recipes, 'tags': _tags},
        _ => _ticks,
      };
      try {
        await file.parent.create(recursive: true);
        // written beside, then swapped in: a phone that dies half way keeps the old copy
        final beside = File('${file.path}.new');
        await beside.writeAsString(jsonEncode(data), flush: true);
        await beside.rename(file.path);
      } catch (e) {
        AppLog.warning("The copy on this phone couldn't be saved: $e");
      }
    }
  }

  /// Signing out: nothing of the account stays on the phone.
  Future<void> clear() async {
    _saving?.cancel();
    _saving = null;
    _changed.clear();
    _answers = {};
    _recipes = {};
    _tags = {};
    _ticks = [];
    _again?.cancel();
    _notBefore = null;
    _refusals = 0;
    _failedAt = null;
    waiting.value = 0;
    offline.value = false;
    times++;
    await _writing; // what is being written now is finished first, or it would come back after the wipe
    try {
      if (directory != null && await directory!.exists()) await directory!.delete(recursive: true);
    } on FileSystemException catch (e) {
      AppLog.warning("The copy on this phone couldn't be deleted: ${e.message}");
    }
  }
}
