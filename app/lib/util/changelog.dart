/// The app's changelog (CHANGELOG.md, bundled into the app by the build), read into versions for About → What's new.
///
/// The file's shape: `## [1.10.0] - 2026-12-19` starts a version, an optional paragraph follows,
/// `### Added` / `### Changed` / `### Fixed` start its groups, and `- ` starts an item whose text may
/// carry on over the next indented lines; an indented `  - ` is a point under the item above it.
/// `**bold**` stays bold; `backticks` are dropped.
class ChangelogVersion {
  ChangelogVersion(this.version, this.date, this.intro, this.groups);

  final String version;

  /// The release day, or null when the heading has none.
  final DateTime? date;

  /// Any paragraph between the version heading and its first group.
  final String intro;

  final List<ChangelogGroup> groups;
}

class ChangelogGroup {
  ChangelogGroup(this.title, this.items);

  /// "Added", "Changed", "Fixed"… Empty for items listed straight under the version.
  final String title;
  final List<ChangelogItem> items;
}

class ChangelogItem {
  const ChangelogItem(this.text, {this.nested = false});

  final String text;

  /// A point under the item above it.
  final bool nested;

  @override
  bool operator ==(Object other) => other is ChangelogItem && other.text == text && other.nested == nested;

  @override
  int get hashCode => Object.hash(text, nested);

  @override
  String toString() => nested ? '  - $text' : '- $text';
}

/// One run of an item's text: bold or plain.
class ChangelogRun {
  const ChangelogRun(this.text, {this.bold = false});

  final String text;
  final bool bold;

  @override
  bool operator ==(Object other) => other is ChangelogRun && other.text == text && other.bold == bold;

  @override
  int get hashCode => Object.hash(text, bold);

  @override
  String toString() => bold ? '**$text**' : text;
}

final RegExp _versionHeading = RegExp(r'^##\s+\[([^\]]+)\](?:\s*-\s*(\d{4}-\d{2}-\d{2}))?');
final RegExp _groupHeading = RegExp(r'^###\s+(.+?)\s*$');
final RegExp _item = RegExp(r'^(\s*)[-*]\s+(.*)$');

/// Every version in the file, newest first (the file's own order).
List<ChangelogVersion> parseChangelog(String text) {
  final versions = <ChangelogVersion>[];
  String? version;
  DateTime? date;
  final intro = <String>[];
  var groups = <ChangelogGroup>[];
  String? groupTitle;
  var items = <ChangelogItem>[];
  StringBuffer? current;
  var nested = false;

  void endItem() {
    if (current != null) {
      final text = current.toString().trim();
      if (text.isNotEmpty) items.add(ChangelogItem(text, nested: nested));
      current = null;
    }
  }

  void endGroup() {
    endItem();
    if (items.isNotEmpty) groups.add(ChangelogGroup(groupTitle ?? '', items));
    items = <ChangelogItem>[];
    groupTitle = null;
  }

  void endVersion() {
    endGroup();
    if (version != null) {
      versions.add(ChangelogVersion(version!, date, intro.join(' ').trim(), groups));
    }
    version = null;
    date = null;
    intro.clear();
    groups = <ChangelogGroup>[];
  }

  for (final raw in text.split('\n')) {
    final line = raw.trimRight();
    final heading = _versionHeading.firstMatch(line);
    if (heading != null) {
      endVersion();
      version = heading.group(1)!.trim();
      date = heading.group(2) == null ? null : DateTime.tryParse(heading.group(2)!);
      continue;
    }
    if (version == null) continue; // the file's own title and introduction
    final group = _groupHeading.firstMatch(line);
    if (group != null) {
      endGroup();
      groupTitle = group.group(1);
      continue;
    }
    final item = _item.firstMatch(line);
    if (item != null) {
      endItem();
      // a point under an item only once there is an item for it to sit under
      nested = item.group(1)!.length >= 2 && items.isNotEmpty;
      current = StringBuffer(item.group(2)!);
      continue;
    }
    if (line.trim().isEmpty) {
      endItem();
      continue;
    }
    if (current != null) {
      current!
        ..write(' ')
        ..write(line.trim());
    } else if (groupTitle == null && groups.isEmpty && items.isEmpty) {
      intro.add(line.trim());
    }
  }
  endVersion();
  return versions;
}

/// Someone who was away for a year doesn't get a year of it at once.
const _most = 5;

/// What changed for someone who last saw version [seen], up to [now]: the versions after it. Someone who used Dishstash before it
/// kept this ([seen] is null) sees the newest one. The web page does the same (server/app/web/logic/changelog.js).
List<ChangelogVersion> changesSince(List<ChangelogVersion> all, String? seen, String now) {
  final at = all.indexWhere((one) => one.version == now);
  if (at < 0) return const [];
  final last = all.indexWhere((one) => one.version == seen);
  if (last >= 0 && last <= at) return const []; // the same, or gone back to an older one
  return all.sublist(at, last < 0 ? at + 1 : (last < at + _most ? last : at + _most));
}

/// An item's text as runs of plain and **bold**, with `backticks` dropped.
List<ChangelogRun> changelogRuns(String text) {
  final clean = text.replaceAll('`', '');
  final runs = <ChangelogRun>[];
  final parts = clean.split('**');
  for (var i = 0; i < parts.length; i++) {
    if (parts[i].isEmpty) continue;
    // An unmatched ** at the end leaves an odd count: its text stays plain.
    final bold = i.isOdd && i < parts.length - 1;
    runs.add(ChangelogRun(parts[i], bold: bold));
  }
  return runs;
}

const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/// "19 Dec 2026".
String changelogDate(DateTime date) => '${date.day} ${_months[date.month - 1]} ${date.year}';
