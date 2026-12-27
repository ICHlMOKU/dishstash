/// What stayed off the grocery list because it's always at home, for the message after adding a recipe or a week.
String stayedOff(Object? names) {
  final all = [for (final name in names is List ? names : const []) '$name'];
  if (all.isEmpty) return '';
  final some = all.take(3).toList();
  final listed = all.length > 3
      ? '${some.join(', ')} and ${all.length - 3} more'
      : some.length == 1
          ? some.single
          : '${some.take(some.length - 1).join(', ')} and ${some.last}';
  return ' Always at home, so left off: $listed.';
}
