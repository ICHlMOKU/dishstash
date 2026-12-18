import '../api/models.dart';

/// How much room something takes, the way people say it: "320 MB", "1.2 GB".
String formatBytes(int bytes) {
  const mb = 1024 * 1024;
  if (bytes < mb) return bytes == 0 ? '0 MB' : '${(bytes / 1024).ceil()} KB';
  if (bytes < 1024 * mb) return '${(bytes / mb).round()} MB';
  return '${_trim(bytes / (1024 * mb))} GB';
}

/// A storage limit in MB as people say it: "500 MB", "1 GB", "1.5 GB".
String formatLimitMb(int mb) => mb < 1024 ? '$mb MB' : '${_trim(mb / 1024)} GB';

String _trim(double value) {
  final text = value.toStringAsFixed(1);
  return text.endsWith('.0') ? text.substring(0, text.length - 2) : text;
}

/// The line under a person in People: "12 of 50 AI today · 320 MB of 1 GB".
String usageLine(Member person) {
  final ai = person.aiSource == 'own'
      ? '${person.aiUsedToday} AI today (own keys)'
      : !person.aiAllowed && !person.isAdmin
          ? 'Your AI off'
          : person.aiDailyLimit == null || person.isAdmin
          ? '${person.aiUsedToday} AI today'
          : '${person.aiUsedToday} of ${person.aiDailyLimit} AI today';
  final storage = person.storageLimitMb == null || person.isAdmin
      ? formatBytes(person.storageUsedBytes)
      : '${formatBytes(person.storageUsedBytes)} of ${formatLimitMb(person.storageLimitMb!)}';
  return '$ai  ·  $storage';
}

/// What someone typed for a limit: empty is no limit; storage is typed in GB ("1", "0.5").
int? readAiLimit(String text) {
  final value = text.trim();
  if (value.isEmpty) return null;
  final number = int.tryParse(value);
  return number == null || number < 0 ? -1 : number;
}

int? readStorageLimitMb(String text) {
  final value = text.trim().replaceAll(',', '.');
  if (value.isEmpty) return null;
  final gb = double.tryParse(value);
  return gb == null || gb < 0 ? -1 : (gb * 1024).round();
}

/// The GB to show in the field for a saved limit: 1024 → "1", 512 → "0.5".
String storageFieldText(int? mb) => mb == null ? '' : _trimGb(mb / 1024);

String _trimGb(double gb) {
  var text = gb.toStringAsFixed(2);
  while (text.contains('.') && (text.endsWith('0') || text.endsWith('.'))) {
    text = text.substring(0, text.length - 1);
  }
  return text;
}
