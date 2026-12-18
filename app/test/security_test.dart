import 'dart:convert';

import 'package:dishstash/api/api.dart';
import 'package:dishstash/state/app_state.dart';
import 'package:dishstash/util/secure_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('plain http only for addresses on the home network', () {
    for (final home in ['192.168.86.150', '10.0.0.5', '172.20.1.2', '127.0.0.1', 'localhost', 'tower', 'nas.local', 'fd00::5']) {
      expect(Api.isHomeAddress(home), isTrue, reason: home);
    }
    for (final internet in ['203.0.113.5', '8.8.8.8', '172.32.0.1', 'recipes.example.com', '2606:4700::1111']) {
      expect(Api.isHomeAddress(internet), isFalse, reason: internet);
    }
    expect(Api.normalizeServer('192.168.1.20:8484'), 'http://192.168.1.20:8484');
    expect(Api.normalizeServer('203.0.113.5:8484'), 'https://203.0.113.5:8484');
    expect(Api.normalizeServer('recipes.example.com/'), 'https://recipes.example.com');
    expect(Api.normalizeServer('tower:8484'), 'http://tower:8484');
  });

  test('a sign-in saved by an older version moves out of the plain settings file', () async {
    SharedPreferences.setMockInitialValues({'server': 'https://recipes.example.com', 'token': 'old-token-123'});
    final state = AppState()
      ..httpClient = MockClient((request) async {
        expect(request.headers['Authorization'], 'Bearer old-token-123');
        if (request.url.path == '/api/auth/status') {
          return http.Response(jsonEncode({'setup_needed': false, 'user': {'id': 1, 'username': 'sam', 'display_name': 'Sam', 'is_admin': true}}), 200);
        }
        return http.Response('[]', 200);
      });
    await state.load();
    expect(state.token, 'old-token-123');
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString('token'), isNull, reason: 'not in the plain settings file any more');
    expect(await SecureStore.read('token'), 'old-token-123');
  });
}
