import 'dart:convert';
import 'dart:io';

import 'package:dishstash/api/api.dart';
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
    kept.tick(1, 5, true);
    kept.tick(1, 5, false);
    kept.tick(1, 5, true);
    expect(kept.waiting.value, 1);
    await Future<void>.delayed(const Duration(milliseconds: 900));

    final after = Kept()..directory = kept.directory;
    await after.load();
    expect(after.waiting.value, 1);
    expect((after.answer('/api/lists/1', null) as Map)['items'][0]['checked'], isTrue);
    await after.sendTicks((list, item, checked) async => false); // still no connection
    expect(after.waiting.value, 1);
    final sent = <String>[];
    await after.sendTicks((list, item, checked) async {
      sent.add('$list $item $checked');
      return true;
    });
    expect(sent, ['1 5 true']);
    expect(after.waiting.value, 0);
    await after.clear();
    expect(await kept.directory!.exists(), isFalse, reason: 'signing out leaves nothing on the phone');
    await folder.delete(recursive: true);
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
