import 'dart:convert';

import 'package:dishstash/util/network_check.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  const found = Lookup(addresses: ['104.21.7.1', '172.67.3.2'], millis: 30);
  const failed = Lookup(problem: 'Failed host lookup', millis: 12);

  test("the verdict says whose DNS failed", () {
    expect(verdict(again: found, other: found, public: found), startsWith('A second try worked'));
    expect(verdict(again: failed, other: found, public: found), contains("this network's DNS failed for this one name"));
    expect(verdict(again: failed, other: failed, public: found), contains("No name could be looked up through this network's DNS"));
    expect(verdict(again: failed, other: failed, public: const Lookup(problem: "couldn't reach it: timeout")),
        contains('no working internet'));
    expect(verdict(again: failed, other: found, public: const Lookup(problem: 'the name does not exist (NXDOMAIN)')),
        contains("the domain's DNS record was missing"));
  });

  test("Cloudflare's public DNS answer is read", () async {
    Uri? asked;
    final client = MockClient((request) async {
      asked = request.url;
      return http.Response(
        jsonEncode({
          'Status': 0,
          'Answer': [
            {'name': 'ashpaz.arminichi.com', 'type': 1, 'data': '104.21.7.1'},
            {'name': 'ashpaz.arminichi.com', 'type': 1, 'data': '172.67.3.2'},
          ],
        }),
        200,
      );
    });
    final result = await askPublicDns('ashpaz.arminichi.com', client: client);
    expect(asked?.host, '1.1.1.1', reason: 'by address, so it needs no look-up itself');
    expect(asked?.queryParameters['name'], 'ashpaz.arminichi.com');
    expect(result.addresses, ['104.21.7.1', '172.67.3.2']);

    final missing = await askPublicDns(
      'ashpaz.arminichi.com',
      client: MockClient((_) async => http.Response(jsonEncode({'Status': 3}), 200)),
    );
    expect(missing.ok, isFalse);
    expect(missing.describe(), contains('NXDOMAIN'));
  });
}
