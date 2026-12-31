/// Writes in the phone's log each time Android changes the network it uses for the internet: Wi-Fi or mobile
/// data, whether it reaches the internet, the Wi-Fi signal, and its DNS. The events come from NetworkWatcher.kt.
library;

import 'dart:async';

import 'package:flutter/services.dart';

import 'app_log.dart';

/// Watches the network for as long as the app runs.
class NetworkWatch {
  NetworkWatch._();

  static const _events = EventChannel('dishstash/network');
  static StreamSubscription<dynamic>? _subscription;
  static String? _last;

  /// The internet goes through Wi-Fi or a cable, as far as the phone said.
  static bool onWifi = false;

  static void start() {
    _subscription ??= _events.receiveBroadcastStream().listen(
      _onEvent,
      onError: (Object e) => AppLog.warning("Couldn't watch the network: $e", source: 'network'),
    );
  }

  static void _onEvent(dynamic data) {
    if (data is! Map) return;
    final event = Map<String, dynamic>.from(data);
    final line = describeNetworkEvent(event);
    onWifi = event['event'] != 'lost' && event['validated'] != false && const ['wifi', 'ethernet'].contains(event['transport']);
    // the signal's exact number moves all the time: a new line only when something else changes
    final same = line.replaceAll(RegExp(r' -?\d+ dBm'), '');
    if (same == _last) return;
    _last = same;
    AppLog.fact('Network', line);
    if (event['event'] == 'lost' || event['validated'] == false || event['event'] == 'error') {
      AppLog.warning(line, source: 'network');
    } else {
      AppLog.info(line, source: 'network');
    }
  }
}

/// One plain line for a network event from NetworkWatcher.kt.
String describeNetworkEvent(Map<String, dynamic> event) {
  if (event['event'] == 'error') return "Couldn't watch the network: ${event['message']}";
  if (event['event'] == 'lost') return 'Lost the network it was using.';
  final transport = switch (event['transport']) {
    'wifi' => 'Wi-Fi',
    'mobile' => 'mobile data',
    'ethernet' => 'Ethernet',
    _ => 'a network',
  };
  final parts = <String>[
    switch (event['validated']) {
      true => 'internet works',
      false => 'connected, but no internet through it',
      _ => 'internet not checked yet',
    },
  ];
  final signal = event['signal'];
  if (signal is int && event['transport'] == 'wifi') parts.add('signal ${_signalWords(signal)} $signal dBm');
  if (event['vpn'] == true) parts.add('through an app routing traffic, such as an adblocker');
  final dns = event['dns'];
  if (dns is List && dns.isNotEmpty) parts.add('DNS ${dns.join(', ')}');
  final privateDns = event['privateDns'];
  if (privateDns is String && privateDns != 'off') parts.add('Private DNS $privateDns');
  return 'Using $transport: ${parts.join(', ')}.';
}

String _signalWords(int dbm) {
  if (dbm >= -60) return 'strong';
  if (dbm >= -70) return 'good';
  if (dbm >= -80) return 'weak';
  return 'very weak';
}
