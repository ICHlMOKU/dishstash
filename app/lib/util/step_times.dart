/// The cooking times written in a step ("simmer for 20 minutes", "۲۰ دقیقه بپزید"), so a timer is one tap away.
library;

class StepTime {
  const StepTime(this.words, this.duration);

  /// As written in the step: "10 to 12 minutes".
  final String words;

  /// How long the timer runs. For "10 to 12 minutes" it's the 10: time to look, not time to regret.
  final Duration duration;
}

const _fractions = {'½': 0.5, '¼': 0.25, '¾': 0.75, '⅓': 1 / 3, '⅔': 2 / 3};

const _hour = r'hours?|hrs?|horas?|heures?|stunden?|std|or[ae]|saat|ساعت|ساعات|ساعة';
const _minute = r'minutes?|mins?|minutos?|minuten|minut[oi]|dakika|dk|دقیقه|دقيقة|دقائق|دقایق';
const _second = r'seconds?|secs?|segundos?|secondes?|sekunden?|second[oi]|saniye|ثانیه|ثانية|ثوان';

const _digits = r'[0-9۰-۹٠-٩]';
const _number = '(?:$_digits+\\s*[½¼¾⅓⅔]|$_digits+\\s+1/2|$_digits+(?:[.,٫/]$_digits+)?|[½¼¾⅓⅔]'
    '|half(?:\\s+an?)?|an?(?=\\s+hour)|one|two|three|نیم|یک|دو|سه)';

final _time = RegExp(
  '(?<![\\w½¼¾⅓⅔.,/])($_number)(?:\\s*(?:-|–|—|to|or|تا|الی|إلى|bis|a|à|ile)\\s*($_number))?[\\s-]*'
  '(?:($_hour)|($_minute)|($_second))(?![\\wآ-ی])'
  // "1 hour 30 minutes", "1 hour and 30 mins", "۱ ساعت و ۳۰ دقیقه"
  '(?:[\\s,]*(?:and|و|y|et|und|e|ve)?\\s*($_digits+)\\s*(?:$_minute)(?![\\wآ-ی]))?',
  caseSensitive: false,
);

double _value(String raw) {
  var text = raw.toLowerCase().trim();
  for (var i = 0; i < 10; i++) {
    text = text.replaceAll(String.fromCharCode(0x06F0 + i), '$i').replaceAll(String.fromCharCode(0x0660 + i), '$i');
  }
  const words = {'half': 0.5, 'half a': 0.5, 'half an': 0.5, 'a': 1.0, 'an': 1.0, 'one': 1.0, 'two': 2.0, 'three': 3.0, 'نیم': 0.5, 'یک': 1.0, 'دو': 2.0, 'سه': 3.0};
  if (words[text] != null) return words[text]!;
  text = text.replaceFirst(RegExp(r'\s+1/2$'), '½');
  for (final MapEntry(key: sign, value: part) in _fractions.entries) {
    if (text.endsWith(sign)) return (double.tryParse(text.substring(0, text.length - 1).trim()) ?? 0) + part;
  }
  if (text == '1/2') return 0.5;
  return double.tryParse(text.replaceAll(RegExp('[,٫/]'), '.')) ?? 0;
}

/// Every time in [step], in order, each once. Times under 10 seconds or over a day aren't for a timer.
List<StepTime> timesIn(String step) {
  final found = <StepTime>[];
  for (final m in _time.allMatches(step)) {
    final amount = _value(m.group(1)!);
    final unit = m.group(3) != null ? 3600 : (m.group(4) != null ? 60 : 1);
    var seconds = (amount * unit).round();
    if (unit == 3600 && m.group(6) != null) seconds += (_value(m.group(6)!) * 60).round();
    if (seconds < 10 || seconds > 24 * 3600) continue;
    if (found.any((t) => t.duration.inSeconds == seconds)) continue;
    found.add(StepTime(m.group(0)!.trim(), Duration(seconds: seconds)));
  }
  return found;
}

/// "20 min", "1 h 30 min", "45 s".
String shortTime(Duration time) {
  final hours = time.inHours, minutes = time.inMinutes % 60, seconds = time.inSeconds % 60;
  return [if (hours > 0) '$hours h', if (minutes > 0) '$minutes min', if (seconds > 0) '$seconds s'].join(' ');
}

/// A countdown: "19:58", "1:02:03".
String clock(Duration left) {
  String two(int n) => n.toString().padLeft(2, '0');
  final hours = left.inHours;
  final rest = '${hours > 0 ? two(left.inMinutes % 60) : left.inMinutes % 60}:${two(left.inSeconds % 60)}';
  return hours > 0 ? '$hours:$rest' : rest;
}
