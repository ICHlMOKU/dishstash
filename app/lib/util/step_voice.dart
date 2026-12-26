/// The natural voice for hands-free cooking, read by the server's AI (ChatGPT or Google Gemini). Steps are fetched
/// ahead, so the next one starts at once. Without an AI that has a voice, or a connection, the phone's own is used.
library;

import 'dart:async';
import 'dart:typed_data';

import '../api/api.dart';
import 'app_log.dart';

class StepVoice {
  StepVoice(this._api, this._recipeId, this._language);

  final Api _api;
  final int _recipeId;
  final String _language;
  final Map<String, Future<Uint8List?>> _fetched = {};
  bool _none = false;

  /// The sound of [text], or null when the phone has to read it itself.
  Future<Uint8List?> fetch(String text) {
    if (_none || text.trim().isEmpty) return Future.value();
    return _fetched[text] ??= _ask(text);
  }

  Future<Uint8List?> _ask(String text) async {
    try {
      return await _api.postForBytes('/api/recipes/$_recipeId/speech', {'text': text, 'language': _language}, const Duration(seconds: 60));
    } on ApiException catch (e) {
      // asked again next time, unless there simply is no such voice here
      unawaited(Future<void>.microtask(() => _fetched.remove(text)));
      if (const [404, 405, 429, 503].contains(e.status)) {
        _none = true;
        AppLog.info("Hands-free uses the phone's own voice: ${e.message}");
      }
      return null;
    }
  }
}
