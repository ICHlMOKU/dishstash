import 'package:dishstash/util/app_log.dart';
import 'package:dishstash/util/log_entries.dart';
import 'package:flutter_test/flutter_test.dart';

LogLine _line(int second, String message, {String task = '', String result = '', String level = 'info'}) => LogLine.fromJson({
      'time': DateTime(2026, 12, 30, 5).add(Duration(milliseconds: second * 1000 + 240)).toIso8601String(),
      'level': level, 'source': 'Saving', 'message': message, 'task': task, 'result': result,
    });

void main() {
  test('two recipes saved at once are two entries, each with its own steps', () {
    final entries = logEntries([
      _line(0, 'Dishstash started'),
      _line(1, 'Saving a link for Sam', task: 'a'),
      _line(2, 'Saving a link for Mina', task: 'b'),
      _line(3, 'Claude gave no answer', task: 'a', level: 'warning'),
      _line(4, 'Sam edited recipe 7'),
      _line(125, 'Saved "Dip" for Sam\n9 ingredients', task: 'a', result: 'saved'),
      _line(126, 'Found 6 of 6 steps in the video', task: 'a'),
    ]);
    expect(entries.map((entry) => entry.head.title), ['Saved "Dip" for Sam', 'Sam edited recipe 7', 'Saving a link for Mina', 'Dishstash started']);
    final dip = entries.first;
    expect(dip.result, 'saved');
    expect(dip.isProblem, isFalse, reason: 'the second try worked');
    expect(dip.steps.map((step) => step.title), ['Saving a link for Sam', 'Claude gave no answer', 'Found 6 of 6 steps in the video']);
    expect(dip.steps.map(dip.after), ['+0.0 s', '+2.0 s', '+2 min 5 s']);
    expect(dip.has('claude DIP'), isTrue);
    expect(dip.has('mina'), isFalse);
    expect(dip.asText(), contains('INFO Saving: Saved "Dip" for Sam\n    9 ingredients\n    +0.0 s Saving: Saving a link for Sam\n    +2.0 s PROBLEM Saving: Claude'));
    expect(entries[2].result, 'working');
    expect(entries[1].result, '');
  });

  test('what needs a look, or came to nothing, is a problem', () {
    for (final (result, problem) in [('saved', false), ('done', false), ('already', false), ('check', true), ('failed', true)]) {
      expect(logEntries([_line(0, 'x', task: 'a', result: result)]).single.isProblem, problem);
    }
    expect(logEntries([_line(0, 'x', level: 'warning')]).single.isProblem, isTrue);
    expect(logEntries(const []), isEmpty);
  });
}
