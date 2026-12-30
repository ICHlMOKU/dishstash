import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api/api.dart';
import '../state/app_state.dart';
import '../util/app_log.dart';
import '../util/format.dart';
import 'common.dart';
import 'translate_sheet.dart';

/// Something said in a video, and when.
class SubtitleLine {
  const SubtitleLine(this.from, this.to, this.text);

  final Duration from;
  final Duration to;
  final String text;

  static SubtitleLine? read(Object? value) {
    if (value case {'from': final num from, 'to': final num to, 'text': final String text}) {
      return SubtitleLine(Duration(milliseconds: (from * 1000).round()), Duration(milliseconds: (to * 1000).round()), text);
    }
    return null;
  }
}

/// The subtitles of one recipe's video: which are on, and asking the server for others. It makes them in the background
/// and keeps them; a language picked before comes by itself with the next video when that has it already.
class SubtitleTrack extends ChangeNotifier {
  SubtitleTrack(this._api, this.recipeId);

  /// The language of the lines as they were said.
  static const spoken = 'spoken';
  static const _lastPicked = 'subtitles';

  final Api _api;
  final int recipeId;

  /// The server can make them: one older than the app can't.
  bool available = false;

  /// What is picked: a language, [spoken], or null for none.
  String? language;
  List<SubtitleLine> _lines = const [];
  bool working = false;

  /// Why there are none, to be told once.
  String message = '';

  /// What is spoken in the video ("de"), once the server has listened to it, and what is there already.
  String? spokenIn;
  List<String> ready = const [];

  Timer? _again;
  bool _gone = false;

  /// Questions in a row that got no answer.
  int _failures = 0;
  static const _mostFailures = 10;

  String get _path => '/api/recipes/$recipeId/subtitles';

  Future<void> open() async {
    try {
      final last = (await SharedPreferences.getInstance()).getString(_lastPicked) ?? '';
      final answer = await _api.get(_path, query: {'language': last.isEmpty ? spoken : last}) as Map;
      if (_gone || language != null) return;
      available = true;
      _about(answer);
      if (last.isNotEmpty && answer['lines'] is List) {
        language = last;
        _lines = _read(answer);
      }
      notifyListeners();
    } catch (_) {
      // an older server, or no connection: the video plays without
    }
  }

  Future<void> pick(String? next) async {
    _again?.cancel();
    _failures = 0;
    language = next;
    _lines = const [];
    message = '';
    working = next != null;
    notifyListeners();
    unawaited(SharedPreferences.getInstance().then((prefs) => prefs.setString(_lastPicked, next ?? '')));
    if (next == null) return;
    try {
      _take(next, await _api.post(_path, {'language': next}) as Map);
    } catch (e) {
      if (!_gone && language == next) _stop('$e');
    }
  }

  void _take(String asked, Map answer) {
    if (_gone || language != asked) return; // another was picked meanwhile
    _failures = 0;
    _about(answer);
    if (answer['status'] == 'working') {
      _again = Timer(const Duration(seconds: 2), () => _follow(asked));
      notifyListeners();
    } else if (answer['lines'] is List) {
      working = false;
      _lines = _read(answer);
      AppLog.info('Subtitles are on', details: '${recipeLanguages[asked] ?? 'as spoken'}, ${_lines.length} lines');
      notifyListeners();
    } else {
      final why = '${answer['message'] ?? ''}';
      _stop(why.isEmpty ? "The subtitles weren't finished. Pick the language again." : why); // the server was restarted
    }
  }

  Future<void> _follow(String asked) async {
    try {
      _take(asked, await _api.get(_path, query: {'language': asked}) as Map);
    } catch (e) {
      if (_gone || language != asked) return;
      // the recipe is gone, or it isn't shared any more: asking again won't change that
      if (e is ApiException && !e.unreachable && !e.temporary) return _stop('$e');
      _failures++;
      if (_failures >= _mostFailures) return _stop("Your server doesn't answer. Tap Subtitles to try again.");
      final wait = e is ApiException && e.wait > const Duration(seconds: 4) ? e.wait : const Duration(seconds: 4);
      _again = Timer(wait, () => _follow(asked));
    }
  }

  void _stop(String why) {
    working = false;
    language = null;
    message = why;
    notifyListeners();
  }

  void _about(Map answer) {
    spokenIn = answer['spoken_in'] as String?;
    ready = [for (final code in (answer['ready'] as List? ?? const [])) '$code'];
  }

  static List<SubtitleLine> _read(Map answer) => [for (final line in answer['lines'] as List) ?SubtitleLine.read(line)];

  /// What is said at this moment, or ''.
  String at(Duration position) {
    for (final line in _lines) {
      if (line.from > position) break;
      if (position < line.to) return line.text;
    }
    return '';
  }

  @override
  void dispose() {
    _gone = true;
    _again?.cancel();
    super.dispose();
  }
}

/// "Subtitles", or the language they are in; a tap picks another.
class SubtitleButton extends StatelessWidget {
  const SubtitleButton({super.key, required this.track});

  final SubtitleTrack track;

  @override
  Widget build(BuildContext context) {
    final on = track.language;
    return TextButton.icon(
      key: const ValueKey('subtitles'),
      style: TextButton.styleFrom(
        backgroundColor: on == null ? Colors.black45 : Colors.white,
        foregroundColor: on == null ? Colors.white : Colors.black,
        padding: const EdgeInsets.symmetric(horizontal: 14),
      ),
      icon: const Icon(Icons.subtitles_rounded, size: 20),
      label: Text(on == null ? 'Subtitles' : recipeLanguages[on] ?? 'As spoken'),
      onPressed: () async {
        final picked = await openSheet<String>(context, (_) => _SubtitleSheet(track: track));
        if (picked != null) await track.pick(picked.isEmpty ? null : picked);
      },
    );
  }
}

/// What is said now, readable on any picture; or that the subtitles are on their way.
class SubtitleWords extends StatelessWidget {
  const SubtitleWords({super.key, required this.track, required this.position});

  final SubtitleTrack track;
  final Duration position;

  @override
  Widget build(BuildContext context) {
    final told = track.working
        ? (track.spokenIn == null ? 'Listening to the video. The first time takes a minute or so.' : 'Translating what is said…')
        : track.at(position);
    if (told.isEmpty) return const SizedBox.shrink();
    return Center(
      child: Container(
        margin: const EdgeInsets.only(bottom: 12),
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
        decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.72), borderRadius: BorderRadius.circular(10)),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (track.working) ...[
              const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white)),
              const SizedBox(width: 10),
            ],
            Flexible(
              child: Text(
                told,
                textAlign: TextAlign.center,
                textDirection: directionOf(told),
                style: Theme.of(context).textTheme.titleMedium?.copyWith(color: Colors.white, height: 1.35, fontSize: track.working ? 14 : 18),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SubtitleSheet extends StatelessWidget {
  const _SubtitleSheet({required this.track});

  final SubtitleTrack track;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final ai = AppScope.of(context).aiEnabled;
    final ready = track.ready;
    final codes = recipeLanguages.keys.where((code) => code != track.spokenIn && (ai || ready.contains(code))).toList()
      // the ones already made first: they open at once
      ..sort((a, b) => (ready.contains(a) ? 0 : 1).compareTo(ready.contains(b) ? 0 : 1));
    Widget option(String code, String label, IconData icon, [String? detail]) => SheetOption(
          icon: code == (track.language ?? '') ? Icons.check_circle : icon,
          label: label,
          detail: detail,
          onTap: () => Navigator.pop(context, code),
        );
    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.75),
        child: ListView(
          shrinkWrap: true,
          padding: const EdgeInsets.only(bottom: 16),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 4),
              child: Text('Subtitles', style: theme.textTheme.headlineSmall),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Text(
                ai
                    ? 'What is said in the video, in any of these languages. They are made once, then kept.'
                    : 'What is said in the video. For other languages, switch on an AI in Settings → Smart import.',
                style: theme.textTheme.bodySmall,
              ),
            ),
            option('', 'Off', Icons.subtitles_off_rounded),
            option(SubtitleTrack.spoken, 'As spoken', Icons.record_voice_over_rounded, recipeLanguages[track.spokenIn]),
            for (final code in codes)
              option(code, recipeLanguages[code]!, ready.contains(code) ? Icons.done_rounded : Icons.translate_rounded, ready.contains(code) ? 'Ready' : null),
          ],
        ),
      ),
    );
  }
}
