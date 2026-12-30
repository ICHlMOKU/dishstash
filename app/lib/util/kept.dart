/// The phone's own copy of your recipes, folders and grocery lists, for when there is no internet or the server is
/// off. The app asks the server first, always; only when it can't be reached does it answer from here. Ticks made
/// on a grocery list meanwhile wait here and are sent when the server is back.
///
/// Kept in the app's private folder on the phone, and wiped on signing out.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:flutter/foundation.dart';

import 'app_log.dart';

/// What came of sending a waiting tick.
enum TickSent {
  /// The server has it.
  done,

  /// There is nothing left to tick: the item is gone, or was changed into another.
  gone,

  /// No connection, or signed out: it goes when that's back.
  noConnection,

  /// The server answered that it can't now: it is asked again after a pause.
  later,

  /// Not sent and not kept: the list on the screen doesn't say which item it is for good, so it could be another one by now.
  unknown,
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

  /// A tick, kept here until the server has it, and on the phone's disk by the time this returns: also when the app is closed or the connection goes in the middle of sending it.
  /// The last one for an item counts. [uid] says which item it was, as its number can have gone to another one by the time it's
  /// sent, and [name] what it was called.
  Map<String, dynamic> tick(int list, int item, bool checked, {String uid = '', String name = ''}) {
    final made = _numbered({'list': list, 'item': item, 'checked': checked, if (uid.isNotEmpty) 'uid': uid, if (name.isNotEmpty) 'was': name});
    _ticks
      ..removeWhere((t) => t['list'] == list && t['item'] == item)
      ..add(made);
    final kept = _answers['/api/lists/$list'];
    if (kept is Map) _putTicksOn('/api/lists/$list', kept);
    waiting.value = _ticks.length;
    _saveTicks();
    if (offline.value) _tellUnkept();
    _save('answers');
    return made;
  }

  String _device = '';
  int _seq = 0;

  /// Which phone this is and a number that only goes up, for every tick: the server leaves an older one alone when it arrives after
  /// a newer one, or twice. The time is part of the number, so it goes up even when the app is closed before it's saved.
  Map<String, dynamic> _numbered(Map<String, dynamic> tick) {
    _seq = max(_seq + 1, now().millisecondsSinceEpoch);
    return tick..addAll({'device': _thisDevice(), 'seq': _seq});
  }

  /// When it couldn't be saved, what is still waiting tells.
  String _thisDevice() {
    if (_device.isEmpty) _device = _ticks.map((t) => '${t['device'] ?? ''}').firstWhere((name) => name.isNotEmpty, orElse: () => '');
    if (_device.isEmpty) {
      final random = Random.secure();
      _device = [for (var i = 0; i < 12; i++) random.nextInt(256).toRadixString(16).padLeft(2, '0')].join();
    }
    return _device;
  }

  /// Whether this is the item that was ticked, not another one with its number.
  static bool _isIt(Map tick, Map item) =>
      item['id'] == tick['item'] && '${item['uid'] ?? ''}' == '${tick['uid'] ?? ''}' && (tick['was'] == null || item['name'] == tick['was']);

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

  /// What was ticked without a connection before the app was updated, and couldn't be sent: those ticks don't say for sure which
  /// item they were for. Shown until it's been read.
  final ValueNotifier<List<String>> unsure = ValueNotifier(const []);

  void unsureRead() {
    unsure.value = const [];
    _saveTicks();
  }

  final Map<int, Future<void>> _turns = {};

  /// One after the other for each item: two on their way at once could arrive the wrong way round.
  Future<T> _inTurn<T>(int item, Future<T> Function() run) {
    final mine = (_turns[item] ?? Future<void>.value()).then((_) => run());
    late final Future<void> over;
    over = mine.then<void>((_) {}, onError: (Object _) {}).whenComplete(() {
      if (identical(_turns[item], over)) _turns.remove(item);
    });
    _turns[item] = over;
    return mine;
  }

  /// Sends one tick of [tick], unless a newer one took its place by the time it's its turn.
  Future<TickSent> deliver(Map<String, dynamic> t, Future<TickSent> Function(Map<String, dynamic> tick) send) => _inTurn(t['item'] as int, () async {
        if (!_ticks.contains(t)) return TickSent.done;
        final mine = times;
        pause = Duration.zero;
        final went = await send(t);
        if (mine != times) return TickSent.noConnection; // signed out meanwhile
        if (went == TickSent.later) {
          var wait = _firstPause * (1 << _refusals.clamp(0, 5));
          if (wait > _longestPause) wait = _longestPause;
          if (pause > wait) wait = pause;
          _refusals++;
          _notBefore = now().add(wait);
          _again?.cancel();
          _again = Timer(wait, () => sendTicks(send));
        } else if (went != TickSent.noConnection) {
          _refusals = 0;
          _notBefore = null;
          _ticks.remove(t); // this one, not a newer one for the same item
          waiting.value = _ticks.length;
          _saveTicks();
        }
        _tellUnkept();
        return went;
      });

  /// Sends the waiting ticks with [send], oldest first. The first one that can't be sent stops it and the rest wait, for a
  /// connection or, when the server is there but in trouble, for longer and longer.
  Future<void> sendTicks(Future<TickSent> Function(Map<String, dynamic> tick) send) async {
    if (_sending || _ticks.isEmpty || (_notBefore?.isAfter(now()) ?? false)) return;
    _sending = true;
    _again?.cancel();
    if (!_ticksSaved) _saveTicks(); // perhaps there's room by now
    var sent = 0;
    try {
      _setAsideUnsure();
      while (_ticks.isNotEmpty) {
        final went = await deliver(_ticks.first, send);
        if (went == TickSent.noConnection || went == TickSent.later) break;
        sent++;
      }
    } finally {
      _sending = false;
    }
    if (sent > 0) AppLog.info('Sent $sent waiting grocery tick${sent == 1 ? '' : 's'}');
  }

  /// A tick that doesn't say which item it was for (from a version before 1.33, or made on a list from a server before that) isn't
  /// guessed: the item with that number and even that name can be another one by now. The person is asked to look instead.
  void _setAsideUnsure() {
    final old = _ticks.where((t) => t['uid'] == null && !_turns.containsKey(t['item'])).toList();
    if (old.isEmpty) return;
    _ticks.removeWhere(old.contains);
    waiting.value = _ticks.length;
    unsure.value = {...unsure.value, for (final t in old) _nameOf(t)}.toList();
    AppLog.info("${old.length} tick${old.length == 1 ? '' : 's'} from before the update weren't sent", details: unsure.value.join(', '));
    _saveTicks();
  }

  String _nameOf(Map t) {
    if (t['was'] != null) return '${t['was']}';
    final items = (_answers['/api/lists/${t['list']}'] as Map?)?['items'] as List? ?? const [];
    return items.whereType<Map>().where((item) => item['id'] == t['item']).map((item) => '${item['name']}').firstOrNull ?? 'something on a list';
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
    if (ticks is Map) {
      _takeTicks(ticks['ticks'], ticks['unsure'], ticks);
    } else if (ticks is List) {
      // until 1.35 these were three files
      _takeTicks(ticks, await read('unsure'), await read('device'));
      // One from before 1.35 has no number. It gets the time this file was written, the same one until the file is written anew: so
      // it can never pass for newer than what was ticked since. The server is told that it's such an old one.
      if (_ticks.any((t) => t['seq'] == null)) {
        final written = (await _file('ticks')!.lastModified()).millisecondsSinceEpoch;
        for (final t in _ticks.where((t) => t['seq'] == null)) {
          t.addAll({'device': _thisDevice(), 'seq': max(1, written), 'old': true});
        }
      }
      _saveTicks();
    }
    waiting.value = _ticks.length;
  }

  void _takeTicks(Object? ticks, Object? names, Object? device) {
    if (ticks is List) _ticks = ticks.whereType<Map>().map((t) => Map<String, dynamic>.from(t)).toList();
    if (names is List) unsure.value = [for (final name in names) '$name'];
    if (device is Map) {
      _device = '${device['device'] ?? ''}';
      _seq = (device['seq'] as num?)?.toInt() ?? 0;
    }
  }

  /// Set when the phone wouldn't say where files can go.
  bool nowhere = false;
  bool _ticksSaved = true;

  /// Ticks are waiting that go when the app is closed, because they couldn't be saved.
  final ValueNotifier<bool> unkept = ValueNotifier(false);

  void _tellUnkept() => unkept.value = _ticks.isNotEmpty && !_ticksSaved;

  /// Everything about ticks, in one small file, now: a phone can stop the app at any moment, and a tick that shows as ticked has to be
  /// there the next time. Written beside and swapped in, so one that dies half way keeps the old file.
  void _saveTicks() {
    final file = _file('ticks');
    if (file == null) {
      _ticksSaved = !nowhere;
    } else {
      try {
        file.parent.createSync(recursive: true);
        File('${file.path}.new')
          ..writeAsStringSync(jsonEncode({'device': _device, 'seq': _seq, 'ticks': _ticks, 'unsure': unsure.value}), flush: true)
          ..renameSync(file.path);
        _ticksSaved = true;
      } on FileSystemException catch (e) {
        if (_ticksSaved) AppLog.warning("Grocery ticks couldn't be saved on this phone: ${e.message}", details: e.osError?.message ?? '');
        _ticksSaved = false;
      }
    }
    if (_ticksSaved) unkept.value = false;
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
        _ => {'recipes': _recipes, 'tags': _tags},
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
    _device = '';
    _seq = 0;
    _again?.cancel();
    _notBefore = null;
    _refusals = 0;
    _failedAt = null;
    waiting.value = 0;
    unsure.value = const [];
    unkept.value = false;
    _ticksSaved = true;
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
