import 'dart:convert';
import 'dart:io';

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
          '/api/lists/1' => {'id': 1, 'items': [{'id': 5, 'name': 'Milk', 'checked': false}]},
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
    expect(sent.last, {'path': '/api/lists/1/items/5', 'checked': true, 'uid': 'aaa', 'was': 'Milk'});
    await state.kept.clear();
  });

  test('signed out it waits; an item that is gone, or another by now, is let go and the next one sent', () async {
    final (state, sent) = ticking([http.Response('{}', 401), http.Response('{}', 404), http.Response('{}', 409), http.Response('{}', 200)]);
    state.kept.tick(1, 6, true, uid: 'bbb', name: 'Tea');
    state.kept.tick(1, 7, true, uid: 'ccc', name: 'Salt');
    await state.sendTicks();
    expect((sent.length, state.kept.waiting.value), (1, 3));
    await state.sendTicks();
    expect((sent.length, state.kept.waiting.value), (4, 0));
    await state.kept.clear();
  });

  test("a tick doesn't show on another item that has its number now, and a newer one with a connection replaces it", () {
    final kept = Kept()..tick(1, 5, true, uid: 'aaa', name: 'Milk');
    bool ticked(Map<String, dynamic> item) {
      final data = {'items': [item]};
      kept.remember('/api/lists/1', null, data);
      return item['checked'] as bool;
    }

    expect(ticked({'id': 5, 'uid': 'aaa', 'name': 'Milk', 'checked': false}), isTrue);
    expect(ticked({'id': 5, 'uid': 'bbb', 'name': 'Milk', 'checked': false}), isFalse);
    expect(ticked({'id': 5, 'uid': 'aaa', 'name': 'Oat milk', 'checked': false}), isFalse);
    kept.ticked(1, 5);
    expect(kept.waiting.value, 0);
  });

  test('ticks of an older version get the name they were made for, or go when nobody knows it', () async {
    final folder = await Directory.systemTemp.createTemp('kept');
    File('${folder.path}/ticks.json').writeAsStringSync('[{"list": 1, "item": 5, "checked": true}, {"list": 1, "item": 9, "checked": true}]');
    File('${folder.path}/answers.json').writeAsStringSync('{"/api/lists/1": {"id": 1, "items": [{"id": 5, "name": "Milk", "checked": true}]}}');
    final kept = Kept()..directory = folder;
    await kept.load();
    final sent = <Map>[];
    await kept.sendTicks((tick) async {
      sent.add(tick);
      return TickSent.done;
    });
    expect(sent, [{'list': 1, 'item': 5, 'checked': true, 'was': 'Milk'}]);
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
