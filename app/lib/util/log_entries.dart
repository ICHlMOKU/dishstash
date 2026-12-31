import 'app_log.dart';

/// What the Logs screen shows as one thing: a single line, or everything the server wrote while it saved one recipe, translated
/// it, made its subtitles or worked out its nutrition.
/// The web page groups them the same way (server/app/web/logic/entries.js).
class LogEntry {
  LogEntry(this.lines) : head = lines.lastWhere((line) => line.result.isNotEmpty, orElse: () => lines.first);

  final List<LogLine> lines;

  /// The line that says how it ended or, while it's still going, how it began.
  final LogLine head;

  bool get isTask => head.task.isNotEmpty;

  /// Saving a recipe, rather than something else the server takes several steps for.
  bool get isSaving => head.task.startsWith('save-');

  /// "saved", "done", "check", "already", "cancelled", "failed" or "working"; empty for a single line.
  String get result => !isTask
      ? ''
      : head.result.isEmpty
          ? 'working'
          : head.result;

  /// A problem on the way that was overcome doesn't make it one: the recipe was saved.
  bool get isProblem => isTask ? result == 'check' || result == 'failed' : head.isProblem;

  List<LogLine> get steps => [for (final line in lines) if (!identical(line, head)) line];

  /// "+3.2 s": how long after the start this step was written.
  String after(LogLine step) {
    final tenths = (step.time.difference(lines.first.time).inMilliseconds / 100).round().clamp(0, 1 << 31);
    return tenths < 1000 ? '+${tenths ~/ 10}.${tenths % 10} s' : '+${tenths ~/ 600} min ${tenths ~/ 10 % 60} s';
  }

  /// Every word asked for is somewhere in it.
  bool has(String asked) {
    final text = lines.map((line) => '${line.source} ${line.message}').join('\n').toLowerCase();
    return asked.toLowerCase().split(RegExp(r'\s+')).every(text.contains);
  }

  String asText() => [
        head.asText(),
        for (final step in steps)
          '    ${after(step)} ${step.isProblem ? 'PROBLEM ' : ''}${step.source}: ${step.message.replaceAll('\n', '\n        ')}',
      ].join('\n');
}

/// Newest first, by when a thing ended (or, still going, when it began).
List<LogEntry> logEntries(List<LogLine> lines) {
  final tasks = <String, List<LogLine>>{};
  final all = <List<LogLine>>[];
  for (final line in lines) {
    if (line.task.isEmpty) {
      all.add([line]);
    } else {
      tasks.putIfAbsent(line.task, () {
        final its = <LogLine>[];
        all.add(its);
        return its;
      }).add(line);
    }
  }
  final place = {for (final (at, line) in lines.indexed) line: at};
  return [for (final its in all) LogEntry(its)]..sort((a, b) => place[b.head]!.compareTo(place[a.head]!));
}
