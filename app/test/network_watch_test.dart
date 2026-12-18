import 'package:dishstash/util/network_watch.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('network changes read as plain lines', () {
    expect(
      describeNetworkEvent({
        'event': 'changed',
        'transport': 'wifi',
        'validated': true,
        'signal': -58,
        'dns': ['192.168.86.1'],
        'privateDns': 'automatic',
      }),
      'Using Wi-Fi: internet works, signal strong -58 dBm, DNS 192.168.86.1, Private DNS automatic.',
    );
    expect(
      describeNetworkEvent({'event': 'changed', 'transport': 'wifi', 'validated': false, 'signal': -83, 'vpn': true}),
      'Using Wi-Fi: connected, but no internet through it, signal very weak -83 dBm, '
      'through an app routing traffic, such as an adblocker.',
    );
    expect(
      describeNetworkEvent({'event': 'available', 'transport': 'mobile', 'validated': true, 'dns': <String>[], 'privateDns': 'off'}),
      'Using mobile data: internet works.',
    );
    expect(describeNetworkEvent({'event': 'lost'}), 'Lost the network it was using.');
    expect(describeNetworkEvent({'event': 'error', 'message': 'no permission'}), "Couldn't watch the network: no permission");
  });
}
