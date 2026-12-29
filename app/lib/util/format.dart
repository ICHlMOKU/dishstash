import 'package:material_ui/material_ui.dart';

String minutesText(int? minutes) {
  if (minutes == null || minutes <= 0) return '';
  final hours = minutes ~/ 60;
  final rest = minutes % 60;
  if (hours > 0 && rest > 0) return '$hours hr $rest min';
  if (hours > 0) return '$hours hr';
  return '$rest min';
}

const sourceNames = {
  'instagram': 'Instagram',
  'tiktok': 'TikTok',
  'youtube': 'YouTube',
  'facebook': 'Facebook',
  'pinterest': 'Pinterest',
  'web': 'Website',
  'photo': 'Scanned',
  'text': 'Pasted',
  'manual': 'Written by you',
};

String sourceName(String kind) => sourceNames[kind] ?? 'Website';

IconData sourceIcon(String kind) {
  switch (kind) {
    case 'instagram':
      return Icons.camera_alt_outlined;
    case 'tiktok':
      return Icons.music_note_outlined;
    case 'youtube':
      return Icons.play_circle_outline;
    case 'facebook':
      return Icons.groups_outlined;
    case 'pinterest':
      return Icons.push_pin_outlined;
    case 'photo':
      return Icons.document_scanner_outlined;
    case 'text':
      return Icons.notes_outlined;
    case 'manual':
      return Icons.edit_outlined;
    default:
      return Icons.public;
  }
}

const _weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

String dayKey(DateTime day) =>
    '${day.year.toString().padLeft(4, '0')}-${day.month.toString().padLeft(2, '0')}-${day.day.toString().padLeft(2, '0')}';

DateTime dateOnly(DateTime value) => DateTime(value.year, value.month, value.day);

DateTime startOfWeek(DateTime value) {
  final day = dateOnly(value);
  return day.subtract(Duration(days: day.weekday - 1));
}

String dayLabel(DateTime day) => '${_weekdays[day.weekday - 1]} ${day.day} ${_months[day.month - 1]}';

String shortDayLabel(DateTime day) => '${_weekdays[day.weekday - 1]} ${day.day}';

String weekLabel(DateTime start) {
  final end = start.add(const Duration(days: 6));
  if (start.month == end.month) return '${start.day}–${end.day} ${_months[end.month - 1]}';
  return '${start.day} ${_months[start.month - 1]} – ${end.day} ${_months[end.month - 1]}';
}

/// The first web link in a piece of shared text, if any.
String? firstUrl(String text) {
  final match = RegExp(r'''https?://[^\s<>"')\]]+''').firstMatch(text);
  if (match == null) return null;
  var url = match.group(0)!;
  while (url.isNotEmpty && '.,;)'.contains(url[url.length - 1])) {
    url = url.substring(0, url.length - 1);
  }
  return url;
}

final _rtlLetter = RegExp(r'[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]');
final _ltrLetter = RegExp(r'[A-Za-z\u00C0-\u024F]');

/// Right to left for text that starts in Persian, Arabic or Hebrew letters, so it lines up on the right;
/// left to right for text that starts in Latin letters; null when there are no letters to go by.
TextDirection? directionOf(String text) {
  for (final rune in text.runes) {
    final letter = String.fromCharCode(rune);
    if (_rtlLetter.hasMatch(letter)) return TextDirection.rtl;
    if (_ltrLetter.hasMatch(letter)) return TextDirection.ltr;
  }
  return null;
}

/// "Cooked once", "Cooked 3 times".
String cookedTimes(int times) => times == 1 ? 'Cooked once' : 'Cooked $times times';

/// Words in a script read from the right, kept apart from the English around them, which would otherwise swap places
/// with their amounts.
String apart(String text) => RegExp(r'[\u0590-\u08FF]').hasMatch(text) ? '\u2068$text\u2069' : text;
