/// What someone cooking can say, in English and Persian (and the word for it in a few more languages).
library;

enum VoiceCommand { next, back, repeat, timer, ingredients, stop }

const _words = <VoiceCommand, List<String>>{
  // the longer things to say come first within each command
  VoiceCommand.stop: ['stop listening', 'stop', 'quit', 'exit', 'تمام', 'بس', 'توقف', 'parar', 'stopp'],
  VoiceCommand.timer: ['start the timer', 'start timer', 'set a timer', 'timer', 'تایمر', 'زمان بگیر'],
  VoiceCommand.ingredients: ['ingredients', 'ingredient', 'مواد لازم', 'مواد', 'ingredientes', 'zutaten'],
  VoiceCommand.repeat: ['say again', 'repeat', 'again', 'دوباره', 'تکرار', 'repite', 'répète', 'wiederholen'],
  VoiceCommand.back: ['go back', 'previous', 'back', 'قبلی', 'قبل', 'برگرد', 'atrás', 'anterior', 'zurück'],
  VoiceCommand.next: ['next step', 'next', 'continue', 'go on', 'بعدی', 'بعد', 'ادامه', 'siguiente', 'suivant', 'weiter', 'avanti', 'التالي'],
};

/// Words around a command that change nothing: "ok, next step please".
const _around = {
  'ok', 'okay', 'please', 'the', 'a', 'to', 'go', 'one', 'step', 'now', 'and', 'then', 'yes', 'hey', 'dishstash', 'that', 'it', 'show',
  'read', 'me', 'again', 'start', 'set', 'لطفا', 'لطفاً', 'برو', 'مرحله', 'مرحلهٔ', 'خب', 'حالا', 'را', 'رو', 'بگو', 'بخون', 'کن', 'به',
};

/// The command in what the phone heard, or null. Only when nothing else was said, so talking to someone in the
/// kitchen ("put the next tray in the oven") doesn't turn the page.
VoiceCommand? commandIn(String heard) {
  final text = heard.toLowerCase().replaceAll(RegExp(r'[^\p{L}\p{N}\s]', unicode: true), ' ').replaceAll(RegExp(r'\s+'), ' ').trim();
  if (text.isEmpty) return null;
  for (final MapEntry(key: command, value: words) in _words.entries) {
    for (final word in words) {
      final padded = ' $text ';
      if (!padded.contains(' $word ')) continue;
      final rest = padded.replaceAll(' $word ', ' ').trim().split(' ').where((w) => w.isNotEmpty && w != word);
      if (rest.every(_around.contains)) return command;
    }
  }
  return null;
}
