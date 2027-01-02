import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import '../util/actions.dart';
import '../util/app_log.dart';
import '../util/kept.dart';
import '../util/network_check.dart';

/// An error with a message that can be shown to the person as-is.
class ApiException implements Exception {
  ApiException(this.message, [this.status = 0, this.reason = '', this.wait = Duration.zero]);

  final String message;
  final int status;

  /// Why the server couldn't be reached, when it couldn't: "lookup" (the name wasn't found), "refused" (nothing
  /// answered on that port), "offline", "timeout", "secure" (the https connection failed) or "unreachable".
  /// Empty when the server answered.
  final String reason;

  /// Nobody answered, or only the tunnel in front of a server that is off: not something the server decided.
  bool get unreachable => reason.isNotEmpty || (status >= 502 && status <= 504) || (status >= 520 && status <= 530);

  /// The server is there and may well do it when it's asked again: it's in trouble, or has too much to do.
  bool get temporary => status == 408 || status == 425 || status == 429 || status >= 500;

  /// How long the server said to wait before asking again.
  final Duration wait;

  @override
  String toString() => message;
}

/// A photo to upload.
class UploadFile {
  UploadFile(this.bytes, this.filename);

  final Uint8List bytes;
  final String filename;
}

/// Talks to the Dishstash server.
class Api {
  Api(this.baseUrl, this.token, {http.Client? client, this.kept}) : _client = client ?? _shared;

  /// One for all, so its connections are used again instead of left open when someone signs in or out.
  static final _shared = http.Client();

  final String baseUrl;
  final String? token;
  final http.Client _client;

  /// The phone's own copy, which answers when the server can't be reached. Null for a server not signed in to yet.
  final Kept? kept;

  static const _timeout = Duration(seconds: 40);

  /// Turns "recipes.example.com" into "https://recipes.example.com" and drops a trailing slash.
  static String normalizeServer(String input) {
    var value = input.trim();
    while (value.endsWith('/')) {
      value = value.substring(0, value.length - 1);
    }
    if (value.isEmpty) return value;
    if (!value.startsWith('http://') && !value.startsWith('https://')) {
      final place = value.split('/').first;
      final six = InternetAddress.tryParse(place);
      if (six != null && six.type == InternetAddressType.IPv6) value = '[$place]${value.substring(place.length)}';
      // https unless it's an address on the home network, where a server usually has no certificate
      final host = Uri.tryParse('http://$value')?.host ?? '';
      value = '${isHomeAddress(host) ? 'http' : 'https'}://$value';
    }
    return value;
  }

  String imageUrl(String? path) {
    if (path == null || path.isEmpty) return '';
    if (path.startsWith('http://') || path.startsWith('https://')) {
      final uri = Uri.tryParse(path);
      return uri != null && (uri.scheme == 'https' || isHomeAddress(uri.host)) ? path : '';
    }
    return '$baseUrl$path';
  }

  /// An address on the home network (or this phone), where plain http is allowed: localhost, a name without
  /// dots (tower), a .local or .lan name, or a private address (192.168.x, 10.x, 172.16-31.x, 169.254.x, fd00::).
  /// Anything else is on the internet and must use https.
  static bool isHomeAddress(String host) {
    final name = host.toLowerCase().replaceAll('[', '').replaceAll(']', '');
    if (name.isEmpty) return false;
    if (name == 'localhost' || name.endsWith('.local') || name.endsWith('.lan') || name.endsWith('.home.arpa')) return true;
    final four = RegExp(r'^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$').firstMatch(name);
    if (four != null) {
      final a = int.parse(four.group(1)!), b = int.parse(four.group(2)!);
      return a == 10 || a == 127 || (a == 192 && b == 168) || (a == 172 && b >= 16 && b <= 31) || (a == 169 && b == 254);
    }
    if (name.contains(':')) return name == '::1' || name.startsWith('fd') || name.startsWith('fc') || name.startsWith('fe80');
    return !name.contains('.');
  }

  /// How this phone names itself when it signs in ("Google Pixel 11 Pro XL"), set at start.
  static String deviceName = '';

  Map<String, String> get _headers => {
        'Accept': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
        if (deviceName.isNotEmpty) 'X-Dishstash-Device': deviceName,
      };

  Uri _uri(String path, [Map<String, String>? query]) {
    final uri = Uri.parse('$baseUrl$path');
    if (query == null || query.isEmpty) return uri;
    return uri.replace(queryParameters: query);
  }

  Future<dynamic> get(String path, {Map<String, String>? query, Duration timeout = _timeout}) async {
    final kept = this.kept;
    final signedIn = kept?.times; // an answer that comes after signing out isn't kept
    if (kept != null && kept.justFailed) {
      final copy = kept.answer(path, query);
      if (copy != null) return copy;
    }
    try {
      // with a copy to show, nobody waits 40 seconds in a shop with a bad signal
      final patience = kept?.answer(path, query) != null ? const Duration(seconds: 8) : timeout;
      final data = await _send('GET $path', () => _client.get(_uri(path, query), headers: _headers), timeout: patience);
      if (kept?.times == signedIn) kept?.remember(path, query, data);
      return data;
    } on ApiException catch (e) {
      final copy = e.unreachable ? kept?.answer(path, query) : null;
      if (copy != null) return copy;
      rethrow;
    }
  }

  /// [timeout] is longer for the few things an AI on a small machine takes minutes over.
  Future<dynamic> post(String path, [Object? body, Duration timeout = _timeout]) {
    return _send('POST $path', () => _client.post(
          _uri(path),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode(body ?? <String, dynamic>{}),
        ), timeout: timeout);
  }

  /// Like [post], for an answer that is a sound rather than words.
  Future<Uint8List> postForBytes(String path, Object body, Duration timeout) async {
    final data = await _send('POST $path', () => _client.post(
          _uri(path),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode(body),
        ), timeout: timeout, bytes: true);
    return data as Uint8List;
  }

  Future<dynamic> put(String path, [Object? body]) {
    return _send('PUT $path', () => _client.put(
          _uri(path),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode(body ?? <String, dynamic>{}),
        ));
  }

  Future<dynamic> delete(String path) {
    return _send('DELETE $path', () => _client.delete(_uri(path), headers: _headers));
  }

  Future<dynamic> upload(String path, String field, List<UploadFile> files, {Map<String, String>? fields, Duration timeout = const Duration(seconds: 120)}) {
    return _send('POST $path', () async {
      final request = http.MultipartRequest('POST', _uri(path));
      request.headers.addAll(_headers);
      if (fields != null) request.fields.addAll(fields);
      for (final file in files) {
        request.files.add(http.MultipartFile.fromBytes(field, file.bytes, filename: file.filename));
      }
      final streamed = await _client.send(request);
      return http.Response.fromStream(streamed);
    }, timeout: timeout);
  }

  /// The server's name couldn't be looked up: find out why, in the background, and log it.
  void _diagnose(String reason) {
    final host = Uri.tryParse(baseUrl)?.host ?? '';
    if (reason == 'lookup' && host.isNotEmpty && InternetAddress.tryParse(host) == null) {
      unawaited(afterFailedLookup(host));
    }
  }

  /// Sorts the phone's own words for a failed connection into a [ApiException.reason].
  static String _whyUnreachable(String detail) {
    final text = detail.toLowerCase();
    if (text.contains('host lookup') || text.contains('no address associated') || text.contains('nodename nor servname')) {
      return 'lookup';
    }
    if (text.contains('connection refused')) return 'refused';
    if (text.contains('network is unreachable')) return 'offline';
    if (text.contains('handshake') || text.contains('certificate')) return 'secure';
    return 'unreachable';
  }

  /// Sends one request; [what] ("GET /api/recipes") names it in the phone's log when it fails.
  Future<dynamic> _send(String what, Future<http.Response> Function() call, {Duration timeout = _timeout, bool bytes = false}) async {
    try {
      final data = await _exchange(what, call, timeout, bytes);
      kept?.reached();
      return data;
    } on ApiException catch (e) {
      if (e.reason == 'timeout' && !what.startsWith('GET')) {
        // an AI taking its time isn't a lost connection
      } else if (e.unreachable) {
        kept?.failed();
      } else {
        kept?.reached();
      }
      rethrow;
    }
  }

  /// What exactly was changed, as the server says it: "favourite: no → yes". Its first line is what was done, which the
  /// phone has its own words for.
  static List<String> _said(http.Response response) {
    try {
      return Uri.decodeComponent(response.headers['x-dishstash-said'] ?? '').split('\n').skip(1).toList();
    } catch (_) {
      return const [];
    }
  }

  Future<dynamic> _exchange(String what, Future<http.Response> Function() call, Duration timeout, bool bytes) async {
    http.Response response;
    final clock = Stopwatch()..start();
    String took() => '${(clock.elapsedMilliseconds / 1000).toStringAsFixed(1)} s';
    try {
      response = await call().timeout(timeout);
    } on TimeoutException {
      AppLog.warning('$what: no answer within ${timeout.inSeconds} s', source: 'server', details: 'server $baseUrl');
      throw ApiException('Your server took too long to answer. Try again.', 0, 'timeout');
    } on SocketException catch (e) {
      final detail = [e.message, e.osError?.message].whereType<String>().where((part) => part.isNotEmpty).join(': ');
      AppLog.warning("$what: can't reach the server ($detail)", source: 'server', details: 'server $baseUrl · gave up after ${took()}');
      _diagnose(_whyUnreachable(detail));
      throw ApiException("Can't reach your server. Check you're online and the server address is right.", 0, _whyUnreachable(detail));
    } on http.ClientException catch (e) {
      AppLog.warning("$what: can't reach the server (${e.message})", source: 'server', details: 'server $baseUrl · gave up after ${took()}');
      _diagnose(_whyUnreachable(e.message));
      throw ApiException("Can't reach your server. Check you're online and the server address is right.", 0, _whyUnreachable(e.message));
    } on HandshakeException catch (e) {
      AppLog.warning('$what: secure connection failed (${e.message})', source: 'server', details: 'server $baseUrl · gave up after ${took()}');
      throw ApiException("Your server's secure connection failed. Check the address starts with the right https or http.", 0, 'secure');
    }
    if (bytes && response.statusCode == 200) return response.bodyBytes;
    final text = utf8.decode(response.bodyBytes, allowMalformed: true);
    dynamic data;
    var ours = true;
    if (text.isNotEmpty) {
      try {
        data = jsonDecode(text);
      } on FormatException {
        ours = false;
      }
    }
    if (response.statusCode >= 200 && response.statusCode < 300) {
      if (!ours) {
        // a hotel's sign-in page, or a proxy's own: as good as no answer from the server
        AppLog.warning('$what: something other than Dishstash answered', source: 'server', details: 'server $baseUrl · ${response.headers['content-type'] ?? ''}');
        throw ApiException("Something other than your server answered. On a hotel's or shop's Wi-Fi, sign in to that Wi-Fi first.", response.statusCode, 'format');
      }
      rememberNames(what.substring(what.indexOf(' ') + 1), data);
      final done = describeAction(what) ?? describeRead(what);
      final size = '${(response.bodyBytes.length / 1024).toStringAsFixed(1)} KB';
      if (done != null) {
        AppLog.info(withNames(done), details: [..._said(response), 'the server answered ${response.statusCode} in ${took()} · $size'].join('\n'));
      } else if (clock.elapsed > const Duration(seconds: 4)) {
        AppLog.warning('Slow answer: $what', source: 'server', details: '${took()} · $size');
      }
      return data;
    }
    var message = 'Something went wrong (error ${response.statusCode}).';
    if (data is Map && data['detail'] is String) {
      message = data['detail'] as String;
    } else if (data is Map && data['detail'] is List) {
      message = 'Some details are missing or not right.';
    } else if (response.statusCode == 404 && data == null) {
      message = "That address doesn't look like a Dishstash server.";
    }
    AppLog.warning('$what: ${response.statusCode} $message', source: 'server', details: 'answered in ${took()} · server $baseUrl');
    final wait = int.tryParse(response.headers['retry-after'] ?? '') ?? 0;
    throw ApiException(message, response.statusCode, '', Duration(seconds: wait.clamp(0, 3600)));
  }
}
