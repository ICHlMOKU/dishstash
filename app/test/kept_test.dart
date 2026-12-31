import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:dishstash/api/api.dart';
import 'package:dishstash/api/models.dart';
import 'package:dishstash/state/app_state.dart';
import 'package:dishstash/util/kept.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  var up = true;
  var time = DateTime(2026, 12, 27, 12);
  late List<String> asked;
  setUp(() {
    up = true;
    asked = [];
    Kept.now = () => time;
  });
  tearDown(() => Kept.now = DateTime.now);

  Api apiWith(Kept kept, {int downStatus = 0}) => Api('https://recipes.example.com', 'x', kept: kept, client: MockClient((request) async {
        asked.add('${request.method} ${request.url.path}');
        if (!up) {
          if (downStatus > 0) return http.Response('<html>', downStatus);
          throw http.ClientException('Connection refused', request.url);
        }
        final Object body = switch (request.url.path) {
          '/api/recipes' => [
              {'id': 1, 'title': 'Lemon pasta', 'total_minutes': 20},
              {'id': 2, 'title': 'Banana bread', 'total_minutes': 70},
            ],
          '/api/recipes/1' => {'id': 1, 'title': 'Lemon pasta', 'ingredients': [{'text': '200g spaghetti'}]},
          '/api/lists/1' => {'id': 1, 'items': [{'id': 5, 'uid': 'aaa', 'name': 'Milk', 'checked': false}]},
          _ => {'ok': true},
        };
        return http.Response(jsonEncode(body), 200);
      }));

  test('what was seen still opens without a connection, and search works on it', () async {
    final kept = Kept();
    final api = apiWith(kept);
    await api.get('/api/recipes', query: {'q': '', 'sort': 'new'});
    await api.get('/api/recipes/1');
    up = false;
    expect((await api.get('/api/recipes/1') as Map)['title'], 'Lemon pasta');
    expect(kept.offline.value, isTrue);
    expect((await api.get('/api/recipes', query: {'q': 'spaghetti', 'sort': 'new'}) as List).single['id'], 1);
    expect([for (final r in await api.get('/api/recipes', query: {'q': '', 'sort': 'az'}) as List) r['id']], [2, 1]);
    // something never seen can't be shown
    await expectLater(api.get('/api/recipes/2'), throwsA(isA<ApiException>()));

    up = true;
    time = time.add(const Duration(seconds: 10));
    await api.get('/api/recipes/1');
    expect(kept.offline.value, isFalse);
  });

  test('moments after a failure the phone answers at once instead of asking again', () async {
    final kept = Kept();
    final api = apiWith(kept);
    await api.get('/api/recipes/1');
    up = false;
    await api.get('/api/recipes/1');
    asked.clear();
    await api.get('/api/recipes/1');
    expect(asked, isEmpty);
    time = time.add(const Duration(seconds: 10));
    await api.get('/api/recipes/1');
    expect(asked, ['GET /api/recipes/1']);
  });

  test("a tunnel answering for a server that is off counts as no connection, the server's own no doesn't", () async {
    final kept = Kept();
    final api = apiWith(kept, downStatus: 530);
    await api.get('/api/recipes/1');
    up = false;
    expect((await api.get('/api/recipes/1') as Map)['id'], 1);
    final refusing = apiWith(Kept()..remember('/api/recipes/1', null, {'id': 1}), downStatus: 404);
    await expectLater(refusing.get('/api/recipes/1'), throwsA(isA<ApiException>()));
  });

  test('ticks wait, show on the list, survive a restart and are sent once', () async {
    final folder = await Directory.systemTemp.createTemp('kept');
    final kept = Kept()..directory = Directory('${folder.path}/kept');
    await apiWith(kept).get('/api/lists/1');
    for (final checked in [true, false, true]) {
      kept.tick(1, 5, checked, uid: 'aaa', name: 'Milk');
    }
    expect(kept.waiting.value, 1);
    await Future<void>.delayed(const Duration(milliseconds: 900));

    final after = Kept()..directory = kept.directory;
    await after.load();
    expect(after.waiting.value, 1);
    expect((after.answer('/api/lists/1', null) as Map)['items'][0]['checked'], isTrue);
    await after.sendTicks((tick) async => TickSent.noConnection);
    expect(after.waiting.value, 1);
    final sent = <String>[];
    await after.sendTicks((tick) async {
      sent.add('${tick['list']} ${tick['item']} ${tick['checked']} ${tick['was']}');
      return TickSent.done;
    });
    expect(sent, ['1 5 true Milk']);
    expect(after.waiting.value, 0);
    await after.clear();
    expect(await kept.directory!.exists(), isFalse, reason: 'signing out leaves nothing on the phone');
    await folder.delete(recursive: true);
  });

  /// A phone with one tick on Milk, item 5 of list 1, and a server that gives these answers to it, one after the other.
  (AppState, List<Map<String, dynamic>>) ticking(List<http.Response> answers) {
    final sent = <Map<String, dynamic>>[];
    final state = AppState()
      ..httpClient = MockClient((request) async {
        if (request.method != 'PUT') return http.Response('{}', 200);
        sent.add({'path': request.url.path, ...jsonDecode(request.body) as Map<String, dynamic>});
        return answers.removeAt(0);
      })
      ..server = 'https://recipes.example.com'
      ..token = 'x'
      ..user = User(id: 1, username: 'sam', displayName: 'Sam', isAdmin: true);
    state.kept.tick(1, 5, true, uid: 'aaa', name: 'Milk');
    return (state, sent);
  }

  test('a tick waits out a server in trouble, longer each time, and is there until the server has it', () async {
    final (state, sent) = ticking([
      http.Response('{"detail": "broken"}', 500),
      http.Response('{"detail": "slowly"}', 429, headers: {'retry-after': '60'}),
      http.Response('{"ok": true}', 200),
    ]);
    Future<void> after(int seconds) async {
      time = time.add(Duration(seconds: seconds));
      await state.sendTicks();
    }

    await after(0);
    expect((sent.length, state.kept.waiting.value), (1, 1));
    await after(5);
    expect(sent.length, 1, reason: 'not again and again');
    await after(11);
    expect((sent.length, state.kept.waiting.value), (2, 1));
    await after(35);
    expect(sent.length, 2, reason: 'the server said a minute');
    await after(30);
    expect((sent.length, state.kept.waiting.value), (3, 0));
    expect(sent.last, {'path': '/api/lists/1/items/5', 'checked': true, 'uid': 'aaa', 'was': 'Milk', 'device': sent.first['device'], 'seq': sent.first['seq']});
    expect(sent.first['device'], isNotEmpty);
    await state.kept.clear();
  });

  test('signed out it waits; an item that is gone, or another by now, is let go and the next one sent', () async {
    final (state, sent) = ticking([http.Response('{}', 401), http.Response('{}', 404), http.Response('{}', 409), http.Response('{"ok": true}', 200)]);
    state.kept.tick(1, 6, true, uid: 'bbb', name: 'Tea');
    state.kept.tick(1, 7, true, uid: 'ccc', name: 'Salt');
    await state.sendTicks();
    expect((sent.length, state.kept.waiting.value), (1, 3));
    await state.sendTicks();
    expect((sent.length, state.kept.waiting.value), (4, 0));
    await state.kept.clear();
  });

  test("a tick doesn't show on another item that has its number now", () {
    final kept = Kept()..tick(1, 5, true, uid: 'aaa', name: 'Milk');
    bool ticked(Map<String, dynamic> item) {
      final data = {'items': [item]};
      kept.remember('/api/lists/1', null, data);
      return item['checked'] as bool;
    }

    expect(ticked({'id': 5, 'uid': 'aaa', 'name': 'Milk', 'checked': false}), isTrue);
    expect(ticked({'id': 5, 'uid': 'bbb', 'name': 'Milk', 'checked': false}), isFalse);
    expect(ticked({'id': 5, 'uid': 'aaa', 'name': 'Oat milk', 'checked': false}), isFalse);
  });

  test("ticks of an older version don't say which item they were for: never guessed, and the person is told", () async {
    final folder = await Directory.systemTemp.createTemp('kept');
    File('${folder.path}/ticks.json').writeAsStringSync('[{"list": 1, "item": 5, "checked": true}, {"list": 1, "item": 9, "checked": true}, '
        '{"list": 1, "item": 7, "checked": true, "was": "Tea"}, {"list": 1, "item": 8, "checked": true, "was": "Salt", "uid": "ccc"}]');
    File('${folder.path}/answers.json').writeAsStringSync('{"/api/lists/1": {"id": 1, "items": [{"id": 5, "name": "Milk", "checked": true}]}}');
    final kept = Kept()..directory = folder;
    await kept.load();
    final sent = <Object?>[];
    await kept.sendTicks((tick) async {
      sent.add(tick['was']);
      return TickSent.done;
    });
    expect(sent, ['Salt']);
    expect(kept.unsure.value, ['Milk', 'something on a list', 'Tea']);
    await Future<void>.delayed(const Duration(milliseconds: 900));
    final after = Kept()..directory = folder;
    await after.load();
    expect((after.unsure.value.length, after.waiting.value), (3, 0));
    after.unsureRead();
    expect(after.unsure.value, isEmpty);
    await kept.clear();
    await after.clear();
  });

  test('a server that takes its time ends with what was picked last, whatever was on its way', () async {
    final kept = Kept();
    final open = <(Map<String, dynamic>, Completer<TickSent>)>[];
    Future<TickSent> send(Map<String, dynamic> tick) {
      final answer = Completer<TickSent>();
      open.add((tick, answer));
      return answer.future;
    }

    Map<String, dynamic> pick(int item, bool checked) => kept.tick(1, item, checked, uid: 'uid $item', name: 'Thing $item');
    Future<void> settle() => Future<void>.delayed(Duration.zero);
    pick(1, true);
    pick(2, true);
    final replay = kept.sendTicks(send);
    await settle();
    final changed = kept.deliver(pick(2, false), send); // while the first one is on its way
    final back = [for (final checked in [false, true, false]) kept.deliver(pick(1, checked), send)]; // and that one itself, three times
    await settle();
    expect([for (final (tick, _) in open) '${tick['item']} ${tick['checked']}'], ['1 true', '2 false']);
    open[1].$2.complete(TickSent.done);
    open[0].$2.complete(TickSent.done);
    await settle();
    await settle();
    open[2].$2.complete(TickSent.done);
    await Future.wait([replay, changed, ...back]);
    expect([for (final (tick, _) in open) '${tick['item']} ${tick['checked']}'], ['1 true', '2 false', '1 false']);
    expect(kept.waiting.value, 0);
  });

  test('a tick with a connection is kept until the server has it, and one for an item that is gone is said', () async {
    final (state, sent) = ticking([http.Response('{}', 503), http.Response('{"ok": true}', 200), http.Response('{"detail": "That item was removed."}', 404)]);
    await state.kept.clear();
    final milk = GroceryItem(id: 5, uid: 'aaa', name: 'Milk', amount: '', category: 'Other', checked: true, recipeTitle: '');
    expect(await state.tick(1, milk), TickSent.noAnswer);
    expect(state.kept.waiting.value, 1);
    state.kept.reached();
    await state.sendTicks();
    await Future<void>.delayed(Duration.zero);
    expect(state.kept.waiting.value, 0);
    expect(await state.tick(1, milk..checked = false), TickSent.gone);
    expect(state.kept.waiting.value, 0);
    expect(sent.map((one) => (one['checked'], one['was'])), [(true, null), (true, 'Milk'), (false, null)]);
    // the second try is the same tick and says so; the next one is a newer one of the same phone
    expect((sent[0]['device'], sent[0]['seq']), (sent[1]['device'], sent[1]['seq']));
    expect(sent[2]['device'], sent[0]['device']);
    expect(sent[2]['seq'] as int, greaterThan(sent[0]['seq'] as int));
    await state.kept.clear();
  });

  test("only the server's own ok says that a tick arrived", () async {
    for (final answer in ['{"login_required": true}', 'null', '{"ok": false}', '"ok"', '', '<p>Sign in</p>', '{"newer": true, "seq": 1, "checked": true}']) {
      final (state, sent) = ticking([http.Response(answer, 200), http.Response(answer, 200), http.Response('{"ok": true}', 200)]);
      await state.kept.clear();
      expect(await state.tick(1, GroceryItem(id: 5, uid: 'aaa', name: 'Milk', amount: '', category: 'Other', checked: true, recipeTitle: '')), TickSent.noAnswer, reason: answer);
      for (var i = 0; i < 2; i++) {
        expect(state.kept.waiting.value, 1, reason: answer);
        time = time.add(const Duration(minutes: 1));
        state.kept.reached();
        await state.sendTicks();
      }
      expect((state.kept.waiting.value, sent.length, {for (final one in sent) one['seq']}.length), (0, 3, 1), reason: answer);
      await state.kept.clear();
    }
  });

  test('a pause the server asked for holds for what is ticked meanwhile too', () async {
    GroceryItem thing(int id, {bool checked = true}) => GroceryItem(id: id, uid: 'uid $id', name: 'Thing $id', amount: '', category: 'Other', checked: checked, recipeTitle: '');
    for (final code in [429, 503]) {
      final (state, sent) = ticking([
        http.Response('{"detail": "busy"}', code, headers: {'retry-after': '60'}),
        for (var i = 0; i < 2; i++) http.Response('{"ok": true}', 200),
      ]);
      await state.kept.clear();
      expect((await state.tick(1, thing(5))).name, 'later');
      state.kept.reached(); // something else is answered meanwhile: that doesn't make it shorter
      expect(await state.tick(1, thing(6)), TickSent.noConnection);
      expect(await state.tick(1, thing(6, checked: false)), TickSent.noConnection);
      time = time.add(const Duration(seconds: 59));
      await state.sendTicks();
      expect((sent.length, state.kept.waiting.value), (1, 2), reason: '$code');
      time = time.add(const Duration(seconds: 2));
      await state.sendTicks();
      expect((sent.length, state.kept.waiting.value, sent[1]['checked']), (3, 0, false), reason: '$code');
      await state.kept.clear();
    }
  });

  test("one that was on its way already doesn't end a pause", () async {
    final kept = Kept();
    final slow = Completer<TickSent>();
    final first = kept.deliver(kept.tick(1, 9, true, uid: 'z', name: 'Salt'), (_) => slow.future);
    await kept.deliver(kept.tick(1, 5, true, uid: 'a', name: 'Milk'), (_) async => const TickSent.later(Duration(seconds: 60)));
    slow.complete(TickSent.done);
    await first;
    var sent = 0;
    Future<TickSent> send(Map<String, dynamic> _) async {
      sent++;
      return TickSent.done;
    }

    await kept.deliver(kept.tick(1, 6, true, uid: 'b', name: 'Tea'), send);
    await kept.sendTicks(send);
    expect((sent, kept.waiting.value), (0, 2));
    time = time.add(const Duration(seconds: 61));
    await kept.sendTicks(send);
    expect((sent, kept.waiting.value), (2, 0));
    await kept.clear();
  });

  test("errors with one that arrives in between are about those two, not about the server", () async {
    final kept = Kept();
    for (var item = 1; item <= 4; item++) {
      kept.tick(1, item, true, uid: 'u$item', name: 'thing $item');
    }
    final attempted = <int>[], left = <int>[];
    await kept.sendTicks((tick) async {
      attempted.add(tick['item'] as int);
      return (tick['item'] as int).isOdd ? TickSent.trouble : TickSent.done;
    });
    expect(attempted, [1, 2, 3, 4]);
    time = time.add(const Duration(minutes: 1));
    await kept.sendTicks((tick) async {
      left.add(tick['item'] as int);
      return TickSent.done;
    });
    expect(left, [1, 3]);
    expect(kept.waiting.value, 0);
    await kept.clear();
  });

  test('an item that does not say which one it is for good is neither sent nor kept', () async {
    final (state, sent) = ticking([]);
    await state.kept.clear();
    final milk = GroceryItem(id: 5, name: 'Milk', amount: '', category: 'Other', checked: true, recipeTitle: '');
    expect(await state.tick(1, milk), TickSent.unknown);
    expect((sent.length, state.kept.waiting.value), (0, 0));
    await state.kept.clear();
  });

  test('a waiting tick has the same number after a restart, and the next one a higher one, also when the clock was put back', () async {
    final folder = await Directory.systemTemp.createTemp('kept');
    final kept = Kept()..directory = Directory('${folder.path}/kept');
    kept.tick(1, 5, true, uid: 'aaa', name: 'Milk');
    final before = kept.tick(1, 6, true, uid: 'bbb', name: 'Tea');
    await Future<void>.delayed(const Duration(milliseconds: 900));
    time = time.subtract(const Duration(days: 2));
    final after = Kept()..directory = kept.directory;
    await after.load();
    final seen = <Map<String, dynamic>>[];
    await after.sendTicks((tick) async {
      seen.add(tick);
      return TickSent.done;
    });
    expect((seen.last['device'], seen.last['seq']), (before['device'], before['seq']));
    final next = after.tick(1, 6, false, uid: 'bbb', name: 'Tea');
    expect(next['device'], before['device']);
    expect(next['seq'] as int, greaterThan(before['seq'] as int));
    await kept.clear();
    await after.clear();
    await folder.delete(recursive: true);
  });

  group('on the disk', () {
    late Directory folder;
    setUp(() async => folder = await Directory.systemTemp.createTemp('kept'));
    tearDown(() async => folder.delete(recursive: true));

    /// The app is opened again, right now: whatever wasn't written yet is gone.
    Future<Kept> again() async {
      final kept = Kept()..directory = folder;
      await kept.load();
      return kept;
    }

    Future<List<Map<String, dynamic>>> waiting(Kept kept, [TickSent went = TickSent.noConnection]) async {
      final seen = <Map<String, dynamic>>[];
      await kept.sendTicks((tick) async {
        seen.add(Map.of(tick));
        return went;
      });
      return seen;
    }

    test('a tick is there when the app is stopped the moment after, with its number, and so is the one that took its place', () async {
      final kept = await again();
      final first = Map.of(kept.tick(1, 6, true, uid: 'bbb', name: 'Tea'));
      expect(await waiting(await again()), [first]);
      final second = Map.of(kept.tick(1, 6, false, uid: 'bbb', name: 'Tea'));
      expect(second['seq'] as int, greaterThan(first['seq'] as int));
      expect(await waiting(await again()), [second]);
      // stopped in the middle of writing the next one
      File('${folder.path}/ticks.json.new').writeAsStringSync('{"device": "x", "ti');
      expect(await waiting(await again()), [second]);
      // and once the server has it, it doesn't come back
      expect(await waiting(kept, TickSent.done), [second]);
      expect((await again()).waiting.value, 0);
    });

    test("a phone that can't save says so, sends it all the same, and saves it when it can", () async {
      final kept = await again();
      kept.tick(1, 5, true, uid: 'aaa', name: 'Milk');
      final inTheWay = Directory('${folder.path}/ticks.json.new')..createSync();
      kept.offline.value = true;
      final tea = Map.of(kept.tick(1, 6, true, uid: 'bbb', name: 'Tea'));
      final milk = Map.of(kept.tick(1, 5, false, uid: 'aaa', name: 'Milk'));
      expect((kept.unkept.value, kept.waiting.value, (await again()).waiting.value), (true, 2, 1));
      expect(await waiting(kept), [tea], reason: 'no connection yet');
      inTheWay.deleteSync();
      await waiting(kept);
      expect(kept.unkept.value, isFalse);
      final after = await again();
      expect(await waiting(after, TickSent.done), [tea, milk]);
      // with a connection nobody is told about a tick the server has by then
      inTheWay.createSync();
      kept.offline.value = false;
      await waiting(kept, TickSent.done);
      expect(await kept.deliver(kept.tick(1, 7, true, uid: 'ccc', name: 'Salt'), (_) async => TickSent.done), TickSent.done);
      expect((kept.unkept.value, kept.waiting.value), (false, 0));
      inTheWay.deleteSync();
    });

    test('one of 1.34 never passes for newer than what was ticked since, however often the app is opened', () async {
      final file = File('${folder.path}/ticks.json')
        ..writeAsStringSync('[{"list": 1, "item": 5, "checked": true, "uid": "aaa", "was": "Milk"}]')
        ..setLastModifiedSync(DateTime.utc(2026, 12, 20));
      final inTheWay = Directory('${folder.path}/ticks.json.new')..createSync();
      final kept = await again();
      final [old] = await waiting(kept, TickSent.done);
      expect((old['seq'], old['old']), (DateTime.utc(2026, 12, 20).millisecondsSinceEpoch, true));
      final newer = kept.tick(1, 5, false, uid: 'aaa', name: 'Milk');
      expect(newer['old'], isNull);
      expect((newer['device'], newer['seq'] as int > (old['seq'] as int)), (old['device'], true));
      final [back] = await waiting(await again()); // the file is still what it was
      expect((back['seq'], back['old']), (old['seq'], true));
      inTheWay.deleteSync();
      final [first] = await waiting(await again());
      final [second] = await waiting(await again());
      expect(second, first, reason: 'from now on it has its number in the file');
      expect(jsonDecode(file.readAsStringSync()), isA<Map<String, dynamic>>());
    });

    test('one made by a clock that was ahead: the next one is still above it, also after the app was opened again', () async {
      for (final (restart, sentFirst, full) in [(false, true, false), (true, true, false), (true, false, false), (true, true, true), (true, false, true)]) {
        File('${folder.path}/ticks.json')
          ..writeAsStringSync('[{"list": 1, "item": 5, "checked": true, "uid": "aaa", "was": "Milk"}]')
          ..setLastModifiedSync(time.add(const Duration(minutes: 1)));
        final inTheWay = Directory('${folder.path}/ticks.json.new');
        if (full) inTheWay.createSync();
        var kept = await again();
        if (sentFirst) await waiting(kept, TickSent.done);
        if (restart) kept = await again();
        final newer = kept.tick(1, 5, false, uid: 'aaa', name: 'Milk');
        expect(newer['seq'] as int, greaterThan(time.add(const Duration(minutes: 1)).millisecondsSinceEpoch), reason: '$restart $sentFirst $full');
        if (full) inTheWay.deleteSync();
        File('${folder.path}/ticks.json').deleteSync();
      }
    });

    test('there is room again while the server asked for a pause: what is ticked is saved, though not sent', () async {
      final kept = await again();
      await kept.deliver(kept.tick(1, 5, true, uid: 'aaa', name: 'Milk'), (_) async => const TickSent.later(Duration(minutes: 1)));
      final inTheWay = Directory('${folder.path}/ticks.json.new')..createSync();
      kept.tick(1, 5, false, uid: 'aaa', name: 'Milk');
      inTheWay.deleteSync();
      await kept.sendTicks((_) async => fail('too early'));
      expect((await waiting(await again())).single['checked'], isFalse);
      kept.directory = null;
      await kept.clear();
    });

    test('days in which everything goes wrong at random end with what was picked last', () async {
      for (var seed = 1; seed <= 1500; seed++) {
        await _day(seed, folder, (to) => time = to);
      }
    }, timeout: const Timeout(Duration(minutes: 4)));

    test('the three files of 1.35 become one', () async {
      File('${folder.path}/ticks.json').writeAsStringSync('[{"list": 1, "item": 5, "checked": true, "uid": "aaa", "was": "Milk", "device": "d", "seq": 7}]');
      File('${folder.path}/device.json').writeAsStringSync('{"device": "d", "seq": 4000000000000}');
      File('${folder.path}/unsure.json').writeAsStringSync('["Tea"]');
      final kept = await again();
      expect((kept.unsure.value.single, (await waiting(kept)).single['seq']), ('Tea', 7));
      expect(kept.tick(1, 6, true, uid: 'bbb', name: 'Tea'), containsPair('seq', 4000000000001));
      kept.unsureRead();
      expect((await again()).unsure.value, isEmpty);
    });
  });

  test("one that never gets an answer doesn't hold up the others, and isn't asked for again and again", () async {
    for (final how in [TickSent.noAnswer, TickSent.trouble]) {
      final kept = Kept()
        ..tick(1, 5, true, uid: 'aaa', name: 'Milk')
        ..tick(1, 6, true, uid: 'bbb', name: 'Tea');
      final sent = <Object?>[];
      for (var i = 0; i < 10; i++) {
        // as when something else is answered ten times
        await kept.sendTicks((tick) async {
          sent.add(tick['was']);
          return tick['item'] == 5 ? how : TickSent.done;
        });
      }
      expect((sent.where((name) => name == 'Tea').length, sent.length <= 3, kept.waiting.value), (1, true, 1), reason: '$how $sent');
      kept.tick(1, 5, false, uid: 'aaa', name: 'Milk');
      final last = <Object?>[];
      await kept.sendTicks((tick) async {
        last.add(tick['checked']);
        return TickSent.done;
      });
      expect((last.single, kept.waiting.value), (false, 0), reason: 'a newer one took its place');
      // when it's everything, it stops at the second
      sent.clear();
      for (var item = 1; item < 8; item++) {
        kept.tick(1, item, true, uid: 'u$item', name: 'thing $item');
      }
      for (var i = 0; i < 10; i++) {
        await kept.sendTicks((tick) async {
          sent.add(tick['was']);
          return TickSent.trouble;
        });
      }
      expect(sent.length, 2);
      await kept.clear();
    }
  });

  test('what 1.34 left and was ticked on something else too: the person looks', () async {
    final kept = Kept()..tick(1, 5, true, uid: 'aaa', name: 'Milk');
    await kept.sendTicks((_) async => TickSent.unsure);
    expect((kept.waiting.value, kept.unsure.value.single), (0, 'Milk'));
    await kept.clear();
  });

  test('only new and changed recipes are fetched, and deleted ones go', () {
    final kept = Kept();
    expect(kept.missing([{'id': 1, 'tag': 'a'}, {'id': 2, 'tag': 'b'}]), [1, 2]);
    kept.keepRecipes([{'id': 1, 'tag': 'a'}, {'id': 2, 'tag': 'b'}]);
    expect(kept.missing([{'id': 1, 'tag': 'a'}, {'id': 2, 'tag': 'c'}]), [2]);
    expect(kept.missing([{'id': 2, 'tag': 'b'}]), isEmpty);
    expect(kept.recipeCount, 1);
  });
}

/// A day of shopping in which everything goes wrong at random: no answer, an answer that gets lost, a tick that arrives much later, a
/// server in trouble, a phone that is full, the app stopped and opened again, a clock that is put back. In the end, with all well
/// again, the server has what was picked last, nothing waits, and it wasn't asked again and again. The web page has the
/// same in server/tests/web/ticks_random.mjs.
Future<void> _day(int seed, Directory folder, void Function(DateTime) setTime) async {
  final roll = Random(seed);
  bool chance(double p) => roll.nextDouble() < p;
  T one<T>(List<T> list) => list[roll.nextInt(list.length)];
  final story = <String>[];
  for (final left in folder.listSync()) {
    left.deleteSync(recursive: true);
  }
  var time = DateTime.utc(2026, 12, 1);
  setTime(time);
  void later(Duration by) => setTime(time = time.add(by));
  // when it forgets how far it counted and its clock is put back too, nobody can tell what was later
  final both = seed % 4 == 0, clocks = both || seed % 4 == 1, fills = both || !clocks;
  final has = <int, bool>{}, latest = <String, int>{};
  var asked = 0, well = false, bad = 0.5;

  // the server's rule, as in routes/groceries.py
  TickSent arrive(Map<String, dynamic> t) {
    final item = t['item'] as int, seq = t['seq'] as int, key = '$item ${t['device']}';
    if (seq <= (latest[key] ?? 0)) return TickSent.newer(latest[key]!, has[item] ?? false);
    final others = [
      for (final MapEntry(key: name, value: n) in latest.entries)
        if (name.startsWith('$item ') && name != key) n,
    ];
    if (t['old'] == true && others.contains(seq)) return TickSent.done;
    if (t['old'] == true && others.isNotEmpty && (has[item] ?? false) != t['checked']) return TickSent.unsure;
    latest[key] = seq;
    has[item] = t['checked'] as bool;
    return TickSent.done;
  }

  final underWay = <Map<String, dynamic>>[];
  Future<TickSent> send(Map<String, dynamic> tick) async {
    asked++;
    final t = Map.of(tick);
    await Future<void>.value();
    if (well || !chance(bad)) return arrive(t);
    final how = one(['lost', 'lost', 'answer lost', 'late', 'late', 'trouble', 'busy']);
    story.add('  ${t['item']} ${t['checked']} #${t['seq']}: $how');
    if (how == 'answer lost') arrive(t);
    if (how == 'late') underWay.add(t);
    return switch (how) {
      'trouble' => TickSent.trouble,
      'busy' => const TickSent.later(Duration(seconds: 20)),
      _ => TickSent.noAnswer,
    };
  }

  final wanted = <int, ({bool checked, bool unsaved})>{}, given = <int>{};
  if (chance(0.3)) {
    final left = [1, 2, 3].where((_) => chance(0.6)).toList();
    final ahead = clocks ? one(const [Duration.zero, Duration(minutes: 1), Duration(hours: 1)]) : const Duration(seconds: -5);
    File('${folder.path}/ticks.json')
      ..writeAsStringSync(jsonEncode([
        for (final item in left) {'list': 7, 'item': item, 'uid': 'uid$item', 'was': 'thing $item', 'checked': true},
      ]))
      ..setLastModifiedSync(time.add(ahead));
    story.add('1.34 left $left, clock ahead $ahead');
    for (final item in left) {
      wanted[item] = (checked: true, unsaved: false);
    }
  }
  final inTheWay = Directory('${folder.path}/ticks.json.new');
  Future<Kept> open() async {
    final kept = Kept()..directory = folder;
    await kept.load();
    return kept;
  }

  // the app is stopped: what is on the disk stays as it is
  Future<void> stop(Kept kept) async {
    kept.directory = null;
    await kept.clear();
  }

  var kept = await open();
  for (var step = 0; step < 30; step++) {
    later(Duration(milliseconds: 1 + roll.nextInt(3000)));
    final what = roll.nextDouble();
    if (what < 0.45) {
      final item = one([1, 2, 3]);
      final checked = chance(0.5), full = inTheWay.existsSync();
      story.add('picks $item $checked${full ? ' (full)' : ''}');
      final going = kept.deliver(kept.tick(7, item, checked, uid: 'uid$item', name: 'thing $item'), send);
      wanted[item] = (checked: checked, unsaved: full);
      given.remove(item);
      if (chance(0.7)) await going; // or something else happens meanwhile
    } else if (what < 0.65) {
      later(one(const [Duration.zero, Duration(seconds: 16), Duration(minutes: 2), Duration(minutes: 10)]));
      await kept.sendTicks(send);
    } else if (what < 0.75 && underWay.isNotEmpty) {
      arrive(underWay.removeAt(roll.nextInt(underWay.length)));
    } else if (what < 0.86) {
      story.add('stopped');
      await stop(kept);
      for (final MapEntry(key: item, value: pick) in wanted.entries) {
        if (pick.unsaved) given.add(item); // it said to keep the app open
      }
      kept = await open();
    } else if (what < 0.93 && fills) {
      if (inTheWay.existsSync()) {
        story.add('room again');
        inTheWay.deleteSync();
        await kept.sendTicks(send);
        final saved = await open();
        final there = saved.waiting.value;
        await stop(saved);
        if (there == kept.waiting.value) wanted.updateAll((_, pick) => (checked: pick.checked, unsaved: false));
      } else if (File('${folder.path}/ticks.json') case final file when file.existsSync() && file.readAsStringSync().contains('"device":"')) {
        // a phone that never could save anything has another name each time it's opened, so late ones can't be told apart
        story.add('full');
        inTheWay.createSync();
      }
    } else if (clocks) {
      story.add('clock put back');
      later(one(const [Duration(minutes: -1), Duration(days: -1)]));
    }
    if (chance(0.1)) bad = one([0, 0.5, 1]);
  }
  // all is well again
  well = true;
  if (inTheWay.existsSync()) inTheWay.deleteSync();
  for (var i = 0; i < 8; i++) {
    await kept.sendTicks(send);
    later(const Duration(minutes: 6));
  }
  final look = kept.unsure.value.toSet();
  await stop(kept);
  kept = await open();
  await kept.sendTicks(send);
  while (underWay.isNotEmpty) {
    arrive(underWay.removeAt(roll.nextInt(underWay.length)));
  }
  final wrong = [
    if (!both)
      for (final MapEntry(key: item, value: pick) in wanted.entries)
        if (!given.contains(item) && (has[item] ?? false) != pick.checked && !look.contains('thing $item')) '$item should be ${pick.checked}',
  ];
  expect((wrong.join(', '), kept.waiting.value, asked < 150), ('', 0, true), reason: 'day $seed, asked $asked\n${story.join('\n')}');
  await stop(kept);
}
