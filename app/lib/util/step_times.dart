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

const _units = {
  'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11,
  'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15, 'sixteen': 16, 'seventeen': 17, 'eighteen': 18, 'nineteen': 19,
  'یک': 1, 'دو': 2, 'سه': 3, 'چهار': 4, 'پنج': 5, 'شش': 6, 'شیش': 6, 'هفت': 7, 'هشت': 8, 'نه': 9, 'ده': 10, 'یازده': 11,
  'دوازده': 12, 'سیزده': 13, 'چهارده': 14, 'پانزده': 15, 'پونزده': 15, 'شانزده': 16, 'شونزده': 16, 'هفده': 17, 'هجده': 18, 'نوزده': 19,
};
const _tens = {
  'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60, 'ninety': 90,
  'بیست': 20, 'سی': 30, 'چهل': 40, 'پنجاه': 50, 'شصت': 60, 'نود': 90,
};

/// "twenty five minutes" → "25 minutes", "بیست و پنج دقیقه" → "25 دقیقه", "one and a half hours" → "1½ hours".
String numbersAsDigits(String text) {
  final out = <String>[];
  final words = text
      .replaceAll('\u200c', ' ')
      .replaceAllMapped(RegExp(r'([A-Za-z])-(?=[A-Za-z])'), (m) => '${m[1]} ')
      .split(RegExp(r'\s+'))
      .where((word) => word.isNotEmpty)
      .toList();
  for (var i = 0; i < words.length; i++) {
    final word = words[i].toLowerCase();
    final bare = word.replaceAll(RegExp(r'[.,!?؟،]+$'), '');
    final tail = words[i].substring(bare.length);
    int? value = _tens[bare];
    if (value != null) {
      // "twenty five", "بیست و پنج"
      final joined = i + 2 < words.length && words[i + 1] == 'و';
      final next = joined ? words[i + 2] : (i + 1 < words.length ? words[i + 1] : '');
      final small = _units[next.toLowerCase()];
      if (tail.isEmpty && small != null && small < 10) {
        value += small;
        i += joined ? 2 : 1;
      }
    }
    value ??= _units[bare];
    out.add(value == null ? words[i] : '$value$tail');
  }
  return out
      .join(' ')
      .replaceAllMapped(RegExp(r'\b(an?|\d+) hours? and a half\b', caseSensitive: false), (m) => '${int.tryParse(m[1]!) ?? 1}½ hours')
      .replaceAllMapped(RegExp(r'(\d+) and a half'), (m) => '${m[1]}½')
      .replaceAllMapped(RegExp(r'([0-9۰-۹]+) (ساعت|دقیقه) و نیم'), (m) => '${m[1]}½ ${m[2]}');
}

/// What phones write down for a number said on its own.
const _soundsLikeNumber = {'won': 1, 'to': 2, 'too': 2, 'tree': 3, 'free': 3, 'for': 4, 'fore': 4, 'ate': 8, 'tan': 10, 'then': 10};

/// How long someone said a timer should run: "five minutes", "half an hour", "ten" (minutes), "بیست دقیقه".
Duration? spokenTime(String said) {
  final alone = _soundsLikeNumber[said.trim().toLowerCase()];
  if (alone != null) return Duration(minutes: alone);
  final times = timesIn(said);
  if (times.isNotEmpty) return times.first.duration;
  final number = RegExp(r'(?<![\d۰-۹])([\d۰-۹]{1,3})(?![\d۰-۹])').firstMatch(numbersAsDigits(said))?.group(1);
  final minutes = number == null ? 0 : _value(number).round();
  return minutes < 1 || minutes > 600 ? null : Duration(minutes: minutes);
}

/// Every time in [step], in order, each once. Times under 10 seconds or over a day aren't for a timer.
List<StepTime> timesIn(String step) {
  final found = <StepTime>[];
  for (final m in _time.allMatches(numbersAsDigits(step))) {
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

/// "1 hour 30 minutes", to be read aloud; in Persian "۱ ساعت و ۳۰ دقیقه".
String timeInWords(Duration time, {bool persian = false}) {
  final parts = <String>[];
  for (final (amount, one, many, fa) in [
    (time.inHours, 'hour', 'hours', 'ساعت'),
    (time.inMinutes % 60, 'minute', 'minutes', 'دقیقه'),
    (time.inSeconds % 60, 'second', 'seconds', 'ثانیه'),
  ]) {
    if (amount > 0) parts.add(persian ? '$amount $fa' : '$amount ${amount == 1 ? one : many}');
  }
  return parts.join(persian ? ' و ' : ' ');
}

/// A countdown: "19:58", "1:02:03".
String clock(Duration left) {
  String two(int n) => n.toString().padLeft(2, '0');
  final hours = left.inHours;
  final rest = '${hours > 0 ? two(left.inMinutes % 60) : left.inMinutes % 60}:${two(left.inSeconds % 60)}';
  return hours > 0 ? '$hours:$rest' : rest;
}
