/// What someone cooking can say, in English and Persian (and the word for it in a few more languages).
library;

import '../native.dart';
import 'step_times.dart';

enum VoiceCommand { next, back, repeat, timer, ingredients, stopTimer, stop, ask }

/// Longer things to say come before the shorter ones they contain.
const _words = <VoiceCommand, List<String>>{
  VoiceCommand.stopTimer: [
    'stop the timer', 'stop timer', 'cancel the timer', 'cancel timer', 'turn off the timer', 'تایمر را خاموش کن', 'تایمر رو خاموش کن',
    'تایمر خاموش', 'قطع تایمر',
  ],
  VoiceCommand.stop: ['stop listening', 'stop', 'quit', 'exit', 'تمام', 'بس', 'توقف', 'استاپ', 'parar', 'stopp'],
  VoiceCommand.timer: ['start the timer', 'start timer', 'set a timer', 'set timer', 'timer', 'تایمر', 'زمان بگیر'],
  VoiceCommand.ingredients: ['ingredients', 'ingredient', 'مواد لازم', 'مواد', 'ingredientes', 'zutaten'],
  VoiceCommand.ask: ['i have a question', 'ask a question', 'question', 'ask', 'یک سوال دارم', 'سوال دارم', 'سوال', 'سؤال', 'بپرس', 'pregunta', 'frage'],
  VoiceCommand.repeat: ['say again', 'repeat', 'again', 'دوباره', 'تکرار', 'ریپیت', 'repite', 'répète', 'wiederholen'],
  VoiceCommand.back: ['go back', 'previous', 'back', 'قبلی', 'قبل', 'برگرد', 'بک', 'atrás', 'anterior', 'zurück'],
  VoiceCommand.next: ['next step', 'next', 'continue', 'go on', 'بعدی', 'بعد', 'ادامه', 'نکست', 'siguiente', 'suivant', 'weiter', 'avanti', 'التالي'],
};

/// What phones write down when they mishear a command said on its own, mostly with an accent or a fan running. Only
/// taken when it's the whole of what was heard.
const _soundsLike = <String, VoiceCommand>{
  'necks': VoiceCommand.next, 'neck': VoiceCommand.next, 'nex': VoiceCommand.next, 'nest': VoiceCommand.next, 'text': VoiceCommand.next,
  'nights': VoiceCommand.next, 'max': VoiceCommand.next, 'mixed': VoiceCommand.next, 'nexus': VoiceCommand.next, 'connect': VoiceCommand.next,
  'like next': VoiceCommand.next, 'bag': VoiceCommand.back, 'pack': VoiceCommand.back, 'bak': VoiceCommand.back, 'beck': VoiceCommand.back,
  'bach': VoiceCommand.back, 'black': VoiceCommand.back, 'buck': VoiceCommand.back, 'timers': VoiceCommand.timer, 'time': VoiceCommand.timer,
  'time her': VoiceCommand.timer, 'tamer': VoiceCommand.timer, 'repeats': VoiceCommand.repeat, 'repeated': VoiceCommand.repeat,
  'stopped': VoiceCommand.stop, 'تایمز': VoiceCommand.timer, 'بعدی بعدی': VoiceCommand.next,
};

/// Words around a command that change nothing: "ok, next step please".
const _around = {
  'ok', 'okay', 'please', 'the', 'a', 'to', 'go', 'one', 'step', 'now', 'and', 'then', 'yes', 'hey', 'dishstash', 'that', 'it', 'show',
  'read', 'me', 'again', 'start', 'set', 'um', 'uh', 'so', 'say', 'لطفا', 'لطفاً', 'برو', 'مرحله', 'مرحلهٔ', 'خب', 'حالا', 'را', 'رو', 'بگو',
  'بخون', 'کن', 'به',
};

String _plain(String text) =>
    text.toLowerCase().replaceAll(RegExp(r'[^\p{L}\p{N}\s]', unicode: true), ' ').replaceAll(RegExp(r'\s+'), ' ').trim();

/// The words worth telling the phone about, for its speech recognition.
List<String> commandWords(String language) => [
      for (final words in _words.values)
        for (final word in words)
          if (RegExp('[\u0600-\u06FF]').hasMatch(word) == (language == 'fa' || language == 'ar')) word,
    ];

/// The command in what the phone heard, or null. Only when nothing else was said, so talking to someone in the
/// kitchen ("put the next tray in the oven") doesn't turn the page. [guess] also takes words that sound like one.
VoiceCommand? commandIn(String heard, {bool guess = true}) {
  final text = _plain(heard);
  if (text.isEmpty) return null;
  for (final MapEntry(key: command, value: words) in _words.entries) {
    for (final word in words) {
      final padded = ' $text ';
      if (!padded.contains(' $word ')) continue;
      final rest = padded.replaceAll(' $word ', ' ').trim().split(' ').where((w) => w.isNotEmpty && w != word);
      if (rest.every(_around.contains)) return command;
    }
  }
  return guess ? _soundsLike[text] : null;
}

/// The command at the end of what was heard while [reading] is being read aloud. The phone hears its own voice too,
/// so the command is what comes last, and a word the step itself has doesn't count.
VoiceCommand? commandOver(String heard, String reading) {
  final text = ' ${_plain(heard)}';
  final own = _plain(reading).split(' ').toSet();
  for (final MapEntry(key: command, value: words) in _words.entries) {
    for (final word in words) {
      if (text.endsWith(' $word') && !word.split(' ').any(own.contains)) return command;
    }
  }
  return null;
}

/// Whether all of [heard] is in [reading]: the phone hearing itself.
bool isEcho(String heard, String reading) {
  if (reading.isEmpty) return false;
  final own = _plain(reading).split(' ').toSet();
  return _plain(heard).split(' ').every(own.contains);
}

const _timeWords = {
  'for', 'of', 'in', 'an', 'half', 'minute', 'minutes', 'min', 'mins', 'hour', 'hours', 'second', 'seconds', 'new', 'another', 'with',
  'برای', 'روی', 'از', 'و', 'نیم', 'دقیقه', 'ساعت', 'ثانیه', 'بذار', 'بگذار', 'بگیر', 'ای',
};
final _timerWord = RegExp(r'^(?:timers?|تایمر)$');

/// The time in "timer ten minutes" or "set a 5 minute timer", said in one go; null when it isn't that.
Duration? timerIn(String heard, {String reading = ''}) {
  if (_plain(reading).split(' ').any(_timerWord.hasMatch)) return null; // the step talks about a timer itself
  var words = _plain(numbersAsDigits(heard)).split(' ');
  final at = words.lastIndexWhere(_timerWord.hasMatch);
  if (at < 0) return null;
  if (reading.isNotEmpty) words = words.sublist(at); // what comes before may be the step being read
  final only = words.every((w) => _timerWord.hasMatch(w) || _timeWords.contains(w) || _around.contains(w) || RegExp(r'^\d+$').hasMatch(w));
  if (!only) return null;
  return spokenTime(words.where((w) => !_timerWord.hasMatch(w)).join(' '));
}

final _asks = RegExp(r'^(?:(?:ok|okay|hey|dishstash|please|i have a|یک|یه) )*(?:ask|question|سوال|سؤال|بپرس) (.+)$');
final _asksOver = RegExp(r' (?:ask|question|سوال|سؤال|بپرس) (.+)$');

/// The question in "ask, can I use yogurt instead?", said in one go; null when it isn't that.
String? questionIn(String heard, {String reading = ''}) {
  if (_plain(reading).split(' ').any((w) => w == 'ask' || w == 'question')) return null;
  final text = _plain(heard);
  final asked = (_asks.firstMatch(text) ?? (reading.isEmpty ? null : _asksOver.firstMatch(text)))?.group(1);
  return asked != null && asked.contains(' ') && commandIn(text, guess: false) == null ? asked : null;
}

/// After "ask" was said on its own: what is heard next is the question, unless it's a command or a timer.
String? followUp(String heard, {String reading = ''}) {
  final text = heard.trim();
  if (!text.contains(' ') || isEcho(text, reading) || commandIn(text) != null || timerIn(text) != null) return null;
  return text;
}

/// Turns what the phone hears into commands, each once.
class VoiceEar {
  int _answered = 0;

  /// This stretch of listening already gave its command: the phone repeats what it heard as it goes on.
  bool isAnswered(Heard heard) => heard.session <= _answered;

  void answered(Heard heard) => _answered = heard.session;

  /// The command in [heard] and the words it was in, or null. [reading] is what is being read aloud, or was until a
  /// moment ago. Page turns are taken at the first word; "timer", "stop" and "ask" wait until the
  /// person is done, as "timer ten minutes" or "stop the timer" may still be coming.
  (VoiceCommand, String)? take(Heard heard, {String reading = ''}) {
    if (isAnswered(heard)) return null;
    // the phone's other guesses are only worth looking at once it has settled on them
    for (final text in heard.finished ? heard.texts : heard.texts.take(1)) {
      final alone = isEcho(text, reading) ? null : commandIn(text, guess: heard.finished && reading.isEmpty);
      final command = alone ?? (reading.isEmpty ? null : commandOver(text, reading));
      if (command == null) continue;
      if ((command == VoiceCommand.timer || command == VoiceCommand.stop || command == VoiceCommand.ask) && !heard.finished) return null;
      answered(heard);
      return (command, text);
    }
    return null;
  }
}
