/// When the phone can't look up the server's name, work out why and write it in the phone's log: which network
/// it was on, whether a second try worked, whether other names could be looked up, and what Cloudflare's public
/// DNS said the name points to at that moment. Asked for on 18 Dec, after a day of "Failed host lookup" lines
/// with nothing to tell the phone's network from the domain's DNS record.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import 'app_log.dart';

/// What one look-up found: the addresses, or why there were none.
class Lookup {
  const Lookup({this.addresses = const [], this.problem, this.millis = 0});

  final List<String> addresses;
  final String? problem;
  final int millis;

  bool get ok => addresses.isNotEmpty;

  String describe() => ok
      ? '${addresses.take(3).join(', ')} in $millis ms'
      : 'nothing (${problem ?? 'no answer'}) after $millis ms';
}

/// The network the phone is on, from its network interfaces: "Wi-Fi", "mobile data", and "tun0" when an app such
/// as an adblocker routes the phone's traffic through itself.
Future<String> describeNetwork() async {
  try {
    final interfaces = await NetworkInterface.list(includeLinkLocal: false);
    final kinds = <String>[];
    for (final interface in interfaces) {
      final name = interface.name.toLowerCase();
      if (name.startsWith('wlan')) {
        kinds.add('Wi-Fi (${interface.name})');
      } else if (name.startsWith('rmnet') || name.startsWith('ccmni') || name.startsWith('v4-rmnet')) {
        kinds.add('mobile data (${interface.name})');
      } else if (name.startsWith('tun')) {
        kinds.add('${interface.name}, an app routing traffic such as an adblocker');
      } else if (name != 'lo') {
        kinds.add(interface.name);
      }
    }
    return kinds.isEmpty ? 'no network' : kinds.join(' + ');
  } catch (e) {
    return 'unknown ($e)';
  }
}

/// Looks [host] up the way the app does, through the phone's own DNS.
Future<Lookup> lookUp(String host) async {
  final watch = Stopwatch()..start();
  try {
    final found = await InternetAddress.lookup(host).timeout(const Duration(seconds: 6));
    return Lookup(addresses: [for (final a in found) a.address], millis: watch.elapsedMilliseconds);
  } on TimeoutException {
    return Lookup(problem: 'no answer within 6 s', millis: watch.elapsedMilliseconds);
  } on SocketException catch (e) {
    final detail = [e.message, e.osError?.message].whereType<String>().where((part) => part.isNotEmpty).join(': ');
    return Lookup(problem: detail, millis: watch.elapsedMilliseconds);
  }
}

/// Asks Cloudflare's public DNS (by its address, 1.1.1.1, so it needs no look-up itself) what [host] points to.
Future<Lookup> askPublicDns(String host, {http.Client? client}) async {
  final watch = Stopwatch()..start();
  final web = client ?? http.Client();
  try {
    final uri = Uri.https('1.1.1.1', '/dns-query', {'name': host, 'type': 'A'});
    final response = await web.get(uri, headers: {'accept': 'application/dns-json'}).timeout(const Duration(seconds: 6));
    final data = jsonDecode(response.body) as Map;
    final status = data['Status'];
    final answers = [
      for (final answer in (data['Answer'] as List? ?? const []))
        if (answer is Map && answer['type'] == 1) '${answer['data']}',
    ];
    if (answers.isNotEmpty) return Lookup(addresses: answers, millis: watch.elapsedMilliseconds);
    return Lookup(
      problem: status == 3 ? 'the name does not exist (NXDOMAIN)' : 'no address record (status $status)',
      millis: watch.elapsedMilliseconds,
    );
  } catch (e) {
    return Lookup(problem: "couldn't reach it: $e", millis: watch.elapsedMilliseconds);
  } finally {
    if (client == null) web.close();
  }
}

/// The plain-words verdict from what the four checks found.
String verdict({required Lookup again, required Lookup other, required Lookup public}) {
  if (again.ok) return 'A second try worked: the look-up failure was brief.';
  if (!other.ok && !public.ok) return 'Nothing could be looked up or reached: the phone had no working internet then.';
  if (!other.ok) return "No name could be looked up through this network's DNS (the router's or provider's): it was down.";
  if (!public.ok && public.problem != null && !public.problem!.startsWith("couldn't reach")) {
    return "Cloudflare's public DNS had no address for it either: the domain's DNS record was missing at that moment "
        '(check the record in Cloudflare, and anything that updates it automatically).';
  }
  return "The domain's record is fine (public DNS knows it) and other names worked: this network's DNS failed "
      'for this one name.';
}

DateTime? _lastCheck;

/// Off in widget tests, where the phone's real network can't be used.
bool networkChecksOn = true;

/// After a failed look-up of [host]: run the checks and log one line, at most once every two minutes.
Future<void> afterFailedLookup(String host) async {
  if (!networkChecksOn) return;
  final now = DateTime.now();
  if (_lastCheck != null && now.difference(_lastCheck!) < const Duration(minutes: 2)) return;
  _lastCheck = now;
  final network = await describeNetwork();
  final again = await lookUp(host);
  final other = await lookUp('cloudflare.com');
  final public = await askPublicDns(host);
  AppLog.warning(
    "Couldn't look up $host. Network: $network. Second try: ${again.describe()}. "
    'cloudflare.com: ${other.describe()}. Public DNS: ${public.describe()}. '
    '${verdict(again: again, other: other, public: public)}',
    source: 'network',
  );
}
