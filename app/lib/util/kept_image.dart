/// Recipe photos, kept on the phone once seen, so recipes keep their pictures without internet.
library;

import 'dart:async';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/foundation.dart';
import 'package:flutter/painting.dart';
import 'package:http/http.dart' as http;

class PhotoStore {
  PhotoStore._();

  /// Where photos are kept; null until the app knows (then photos just come from the server).
  static Directory? directory;
  static final _client = http.Client();
  static const _most = 300 * 1024 * 1024;

  /// A photo's name on the server never changes what it shows; the part after ? is a grant that is renewed.
  static String nameOf(String url) => (Uri.tryParse(url)?.path ?? url).replaceAll(RegExp(r'[^A-Za-z0-9._-]'), '_');

  static Future<Uint8List> load(String url) async {
    final folder = directory;
    final file = folder == null ? null : File('${folder.path}/${nameOf(url)}');
    if (file != null && await file.exists()) {
      final bytes = await file.readAsBytes();
      if (bytes.isNotEmpty) return bytes;
    }
    final signedIn = _times;
    final response = await _client.get(Uri.parse(url)).timeout(const Duration(seconds: 40));
    if (response.statusCode != 200 || response.bodyBytes.isEmpty) {
      throw NetworkImageLoadException(statusCode: response.statusCode, uri: Uri.parse(url));
    }
    if (file != null && signedIn == _times) unawaited(_keep(file, response.bodyBytes));
    return response.bodyBytes;
  }

  static int _times = 0; // goes up at every wipe
  static int _number = 0;

  static Future<void> _keep(File file, Uint8List bytes) async {
    final signedIn = _times;
    final beside = File('${file.path}.${_number++}.new'); // the same photo can be on its way twice
    try {
      await file.parent.create(recursive: true);
      await beside.writeAsBytes(bytes, flush: true);
      if (signedIn != _times) {
        await beside.delete();
        return;
      }
      await beside.rename(file.path);
    } on FileSystemException {
      // no room: it comes from the server again next time
    }
  }

  /// Deletes the oldest photos when they take more than 300 MB.
  static Future<void> tidy() async {
    try {
      if (directory == null || !await directory!.exists()) return;
      final files = <(File, FileStat)>[];
      await for (final entry in directory!.list()) {
        if (entry is! File) continue;
        final stat = await entry.stat();
        if (!entry.path.endsWith('.new')) {
          files.add((entry, stat));
        } else if (DateTime.now().difference(stat.modified) > const Duration(hours: 1)) {
          await entry.delete(); // the app was closed while it came in
        }
      }
      var total = files.fold<int>(0, (sum, f) => sum + f.$2.size);
      files.sort((a, b) => a.$2.modified.compareTo(b.$2.modified));
      for (final (file, stat) in files) {
        if (total <= _most) break;
        await file.delete();
        total -= stat.size;
      }
    } on FileSystemException {
      // tried again at the next start
    }
  }

  static Future<void> clear() async {
    _times++;
    try {
      if (directory != null && await directory!.exists()) await directory!.delete(recursive: true);
    } on FileSystemException {
      // nothing to delete
    }
  }
}

@immutable
class KeptImage extends ImageProvider<KeptImage> {
  const KeptImage(this.url);

  final String url;

  @override
  Future<KeptImage> obtainKey(ImageConfiguration configuration) => SynchronousFuture(this);

  @override
  ImageStreamCompleter loadImage(KeptImage key, ImageDecoderCallback decode) =>
      MultiFrameImageStreamCompleter(codec: _read(key, decode), scale: 1, debugLabel: key.url);

  static Future<ui.Codec> _read(KeptImage key, ImageDecoderCallback decode) async {
    try {
      final bytes = await PhotoStore.load(key.url);
      return await decode(await ui.ImmutableBuffer.fromUint8List(bytes));
    } catch (_) {
      // a failed photo isn't remembered as failed: it's tried again the next time it's shown
      scheduleMicrotask(() => PaintingBinding.instance.imageCache.evict(key));
      rethrow;
    }
  }

  /// The photo's name, and which server it is from.
  String get _which => '${Uri.tryParse(url)?.authority} ${PhotoStore.nameOf(url)}';

  @override
  bool operator ==(Object other) => other is KeptImage && other._which == _which;

  @override
  int get hashCode => _which.hashCode;
}
