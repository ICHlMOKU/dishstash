/// The natural voice for hands-free cooking, read by the server's AI (ChatGPT or Google Gemini). Steps are fetched
/// ahead, so the next one starts at once. Without an AI that has a voice, or a connection, the phone's own is used.
library;

import 'dart:async';
import 'dart:typed_data';

import '../api/api.dart';
import 'app_log.dart';

/// Whether an answer about the AI's voice means there simply is none here. Anything else can be better a little later.
bool noVoice(int status, [String why = '']) => status == 404 || status == 405 || (status == 503 && why.contains('switched on'));

class StepVoice {
  StepVoice(this._api, this._recipeId, this._language, {this.rest = const Duration(seconds: 30)});

  final Api _api;
  final int _recipeId;
  final String _language;
  final Map<String, Future<Uint8List?>> _fetched = {};
  bool _none = false;

  /// How long the phone's own voice reads at once after the AI's failed, so a busy AI isn't waited for at every step.
  final Duration rest;
  DateTime _again = DateTime(2000);

  /// The sound of [text], or null when the phone has to read it itself.
  Future<Uint8List?> fetch(String text) {
    if (_none || text.trim().isEmpty) return Future.value();
    final known = _fetched[text];
    if (known != null) return known;
    if (DateTime.now().isBefore(_again)) return Future.value();
    return _fetched[text] = _ask(text);
  }

  Future<Uint8List?> _ask(String text) async {
    try {
      return await _api.postForBytes('/api/recipes/$_recipeId/speech', {'text': text, 'language': _language}, const Duration(seconds: 60));
    } on ApiException catch (e) {
      // asked again a little later, unless there simply is no such voice here: a server from before it, or no AI that has one
      unawaited(Future<void>.microtask(() => _fetched.remove(text)));
      _again = DateTime.now().add(rest);
      if (noVoice(e.status, e.message)) {
        _none = true;
        AppLog.info("Hands-free uses the phone's own voice: ${e.message}");
      }
      return null;
    }
  }
}
