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

/// What came of sending a tick.
class TickSent {
  const TickSent._(this.name, {this.wait = Duration.zero, this.seq = 0, this.checked = false});

  /// The server has it.
  static const done = TickSent._('done');

  /// There is nothing left to tick: the item is gone, or was changed into another.
  static const gone = TickSent._('gone');

  /// Not sent: signed out, the app knows there is no connection, or the server asked for a pause. It goes when that's over.
  static const noConnection = TickSent._('noConnection');

  /// No answer. Mostly that's the connection, but it can be about this one tick.
  static const noAnswer = TickSent._('noAnswer');

  /// The server answered that it couldn't. That can be about this one tick too.
  static const trouble = TickSent._('trouble');

  /// Not sent and not kept: the list on the screen doesn't say which item it is for good, so it could be another one by now.
  static const unknown = TickSent._('unknown');

  /// From before an update, and the person ticked it on something else as well: nobody can say what came first.
  static const unsure = TickSent._('unsure');

  /// The server has too much to do: all of them wait, at least [wait].
  const TickSent.later([Duration wait = Duration.zero]) : this._('later', wait: wait);

  /// The server already has this one or a newer one of this phone, with the number [seq], and the item is [checked].
  const TickSent.newer(int seq, bool checked) : this._('newer', seq: seq, checked: checked);

  final String name;
  final Duration wait;
  final int seq;
  final bool checked;

  @override
  String toString() => name;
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

  static final _keep = RegExp(r'^/api/(recipes|lists|lists/\d+|folders|folders/\d+|me/food)$');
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
          'stars' => ((b['stars'] as num?) ?? 0).compareTo((a['stars'] as num?) ?? 0),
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
      ..removeWhere((t) => t['item'] == item)
      ..add(made);
    _tries.removeWhere((t, _) => t['item'] == item);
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
    _ofThisTime.add(tick);
    return tick..addAll({'device': _thisDevice(), 'seq': _seq});
  }

  /// The ones made since the app was opened.
  final Set<Map<String, dynamic>> _ofThisTime = Set.identity();

  /// The server has a newer one from this phone. Mostly that's so: it is the same one again. But a number that is higher than this
  /// phone ever counted, and than its clock, means that the count was lost: it couldn't be saved, and the clock was put back.
  /// Then one that was made since the app was opened is the newest after all, and gets a number above: true when it did, and
  /// it has to be sent again. Of an older one nobody can say, so the person looks.
  bool _numberedAgain(Map<String, dynamic> t, TickSent told) {
    final here = _ofThisTime.contains(t);
    final lost = told.seq > now().millisecondsSinceEpoch && (told.seq > _seq || (here && told.seq == t['seq'] && !_tries.containsKey(t)));
    _seq = max(_seq, told.seq);
    if (!lost) return false;
    if (here) {
      _numbered(t);
      _saveTicks();
      return true;
    }
    if (told.checked != t['checked']) _lookAgain([t]);
    return false;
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

  /// How often the server asked for a pause.
  int _pauses = 0;
  Timer? _again;

  /// Ticks that couldn't be sent: how often, and not before when they're tried again.
  final Map<Map<String, dynamic>, (int, DateTime?)> _tries = Map.identity();

  static const _firstPause = Duration(seconds: 15), _longestPause = Duration(minutes: 5);

  static Duration _pause(int times) {
    final wait = _firstPause * (1 << (times - 1).clamp(0, 5));
    return wait > _longestPause ? _longestPause : wait;
  }

  /// Whether it's too early. A time that is further off than any pause is from before the clock was put back.
  static bool _early(DateTime? time) => time != null && time.isAfter(now()) && time.difference(now()) <= const Duration(hours: 1);

  /// This one couldn't be sent. It goes behind the others, so that what only goes wrong for one doesn't hold them all up, and waits
  /// longer each time. When there was no answer it's mostly the connection: the first time it's tried again as soon as that's back.
  void _failed(Map<String, dynamic> t, {required bool answered}) {
    final times = (_tries[t]?.$1 ?? 0) + 1;
    _tries[t] = (times, !answered && times == 1 ? null : now().add(_pause(max(1, times - 1))));
  }

  /// All of them wait, also what is ticked meanwhile. Never shorter than it was already.
  void _later(Duration wait) {
    _refusals++;
    _pauses++;
    final pause = _pause(_refusals), until = now().add(wait > pause ? wait : pause);
    if (!_early(_notBefore) || until.isAfter(_notBefore!)) _notBefore = until;
  }

  /// Tries again when it's time to. Without a connection it's the connection coming back that does.
  void _tryAgain(Future<TickSent> Function(Map<String, dynamic> tick) send) {
    _again?.cancel();
    if (_ticks.isEmpty) return;
    var wait = _firstPause;
    final times = _early(_notBefore) ? [_notBefore!] : [for (final t in _ticks) _tries[t]?.$2 ?? now()];
    final first = times.reduce((a, b) => a.isBefore(b) ? a : b);
    if (_early(first) && first.difference(now()) > wait) wait = first.difference(now());
    _again = Timer(wait, () {
      if (!offline.value) sendTicks(send);
    });
  }

  /// Oldest first, and what didn't work before last.
  Map<String, dynamic>? _next() {
    Map<String, dynamic>? best;
    for (final t in _ticks) {
      if (_early(_tries[t]?.$2)) continue;
      if (best == null || (_tries[t]?.$1 ?? 0) < (_tries[best]?.$1 ?? 0)) best = t;
    }
    return best;
  }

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
  Future<TickSent> deliver(Map<String, dynamic> t, Future<TickSent> Function(Map<String, dynamic> tick) send) async {
    final went = await _deliver(t, send);
    if (went.name == 'later') _later(went.wait);
    if (!_sending) _tryAgain(send);
    return went;
  }

  Future<TickSent> _deliver(Map<String, dynamic> t, Future<TickSent> Function(Map<String, dynamic> tick) send) => _inTurn(t['item'] as int, () async {
        if (!_ticks.contains(t)) return TickSent.done;
        if (_early(_notBefore)) return TickSent.noConnection; // it waits with the others
        final mine = times, before = _pauses;
        var went = await send(t);
        if (mine != times) return TickSent.noConnection; // signed out meanwhile
        if (went.name == 'newer') {
          final again = _numberedAgain(t, went) && _ticks.contains(t);
          went = again ? await send(t) : TickSent.done;
          if (mine != times) return TickSent.noConnection;
          if (went.name == 'newer') went = TickSent.done;
        }
        switch (went.name) {
          case 'noConnection':
            break;
          case 'noAnswer' || 'trouble' || 'later':
            _failed(t, answered: went != TickSent.noAnswer);
          default:
            if (went == TickSent.unsure) _lookAgain([t]);
            // one that was on its way already when the server asked for a pause doesn't end it
            if (_pauses == before) _refusals = 0;
            _tries.remove(t);
            _ofThisTime.remove(t);
            _ticks.remove(t); // this one, not a newer one for the same item
            waiting.value = _ticks.length;
            _saveTicks();
        }
        _tellUnkept();
        return went;
      });

  /// Sends the waiting ticks with [send], oldest first and what didn't work before last. What can't be sent stays, for when the
  /// connection is back or, when the server is there but in trouble, for longer and longer.
  Future<void> sendTicks(Future<TickSent> Function(Map<String, dynamic> tick) send) async {
    if (!_ticksSaved) _saveTicks(); // perhaps there's room by now, also when it's too early to send them
    if (_sending || _ticks.isEmpty || _early(_notBefore)) return;
    _sending = true;
    var sent = 0, troubles = 0;
    try {
      _setAsideUnsure();
      for (var t = _next(); t != null; t = _next()) {
        final went = await _deliver(t, send);
        if (went == TickSent.trouble && ++troubles < 2) continue;
        if (went == TickSent.trouble || went.name == 'later') _later(went.wait);
        if (const ['noConnection', 'noAnswer', 'trouble', 'later'].contains(went.name)) break;
        troubles = 0; // it's about the ones that fail, not about all
        sent++;
      }
    } finally {
      _sending = false;
      _tryAgain(send);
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
    _lookAgain(old);
    AppLog.info("${old.length} tick${old.length == 1 ? '' : 's'} from before the update weren't sent", details: unsure.value.join(', '));
    _saveTicks();
  }

  void _lookAgain(List<Map<String, dynamic>> old) => unsure.value = {...unsure.value, for (final t in old) _nameOf(t)}.toList();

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
    // the next one is above all that wait, also when they were made by a clock that was ahead
    for (final t in _ticks) {
      _seq = max(_seq, (t['seq'] as num?)?.toInt() ?? 0);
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
    _tries.clear();
    _ofThisTime.clear();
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
