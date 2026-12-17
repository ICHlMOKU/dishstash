import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

/// An error with a message that can be shown to the person as-is.
class ApiException implements Exception {
  ApiException(this.message, [this.status = 0]);

  final String message;
  final int status;

  @override
  String toString() => message;
}

/// A photo to upload.
class UploadFile {
  UploadFile(this.bytes, this.filename);

  final Uint8List bytes;
  final String filename;
}

/// Talks to the Dishstash server on Unraid.
class Api {
  Api(this.baseUrl, this.token, {http.Client? client}) : _client = client ?? http.Client();

  final String baseUrl;
  final String? token;
  final http.Client _client;

  static const _timeout = Duration(seconds: 40);

  /// Turns "recipes.example.com" into "https://recipes.example.com" and drops a trailing slash.
  static String normalizeServer(String input) {
    var value = input.trim();
    while (value.endsWith('/')) {
      value = value.substring(0, value.length - 1);
    }
    if (value.isEmpty) return value;
    if (!value.startsWith('http://') && !value.startsWith('https://')) {
      final looksLocal = RegExp(r'^(\d{1,3}\.){3}\d{1,3}(:\d+)?$').hasMatch(value) || value.startsWith('localhost');
      value = '${looksLocal ? 'http' : 'https'}://$value';
    }
    return value;
  }

  String imageUrl(String? path) {
    if (path == null || path.isEmpty) return '';
    if (path.startsWith('http')) return path;
    return '$baseUrl$path';
  }

  Map<String, String> get _headers => {
        'Accept': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      };

  Uri _uri(String path, [Map<String, String>? query]) {
    final uri = Uri.parse('$baseUrl$path');
    if (query == null || query.isEmpty) return uri;
    return uri.replace(queryParameters: query);
  }

  Future<dynamic> get(String path, {Map<String, String>? query}) {
    return _send(() => _client.get(_uri(path, query), headers: _headers));
  }

  Future<dynamic> post(String path, [Object? body]) {
    return _send(() => _client.post(
          _uri(path),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode(body ?? <String, dynamic>{}),
        ));
  }

  Future<dynamic> put(String path, [Object? body]) {
    return _send(() => _client.put(
          _uri(path),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode(body ?? <String, dynamic>{}),
        ));
  }

  Future<dynamic> delete(String path) {
    return _send(() => _client.delete(_uri(path), headers: _headers));
  }

  Future<dynamic> upload(String path, String field, List<UploadFile> files, {Map<String, String>? fields}) {
    return _send(() async {
      final request = http.MultipartRequest('POST', _uri(path));
      request.headers.addAll(_headers);
      if (fields != null) request.fields.addAll(fields);
      for (final file in files) {
        request.files.add(http.MultipartFile.fromBytes(field, file.bytes, filename: file.filename));
      }
      final streamed = await _client.send(request);
      return http.Response.fromStream(streamed);
    }, timeout: const Duration(seconds: 120));
  }

  Future<dynamic> _send(Future<http.Response> Function() call, {Duration timeout = _timeout}) async {
    http.Response response;
    try {
      response = await call().timeout(timeout);
    } on TimeoutException {
      throw ApiException('Your server took too long to answer. Try again.');
    } on SocketException {
      throw ApiException("Can't reach your server. Check you're online and the server address is right.");
    } on http.ClientException {
      throw ApiException("Can't reach your server. Check you're online and the server address is right.");
    } on HandshakeException {
      throw ApiException("Your server's secure connection failed. Check the address starts with the right https or http.");
    }
    final text = utf8.decode(response.bodyBytes);
    dynamic data;
    if (text.isNotEmpty) {
      try {
        data = jsonDecode(text);
      } on FormatException {
        data = null;
      }
    }
    if (response.statusCode >= 200 && response.statusCode < 300) {
      return data;
    }
    var message = 'Something went wrong (error ${response.statusCode}).';
    if (data is Map && data['detail'] is String) {
      message = data['detail'] as String;
    } else if (data is Map && data['detail'] is List) {
      message = 'Some details are missing or not right.';
    } else if (response.statusCode == 404 && data == null) {
      message = "That address doesn't look like an Dishstash server.";
    }
    throw ApiException(message, response.statusCode);
  }
}
