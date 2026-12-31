import 'dart:io';

import 'package:dishstash/util/changelog.dart';
import 'package:flutter_test/flutter_test.dart';

const _sample = '''# Changelog

All notable changes to Dishstash.

## [1.2.0] - 2026-12-19

Security, after a review.

### Added
- **About Dishstash** (Settings → About): who made it, and
  **What's new** with every version.
- Plain item with `code` in it.

### Fixed
- A fix.
  - A point under it, that
    carries on.
- Another fix.

## [1.1.0] - 2026-11-02

- An item with no group.

## [1.0.0]

### Changed
- Unclosed **bold stays plain
''';

void main() {
  test('versions, dates, intros, groups and items that carry on over lines', () {
    final versions = parseChangelog(_sample);
    expect(versions.map((v) => v.version), ['1.2.0', '1.1.0', '1.0.0']);

    final newest = versions.first;
    expect(newest.date, DateTime(2026, 12, 19));
    expect(newest.intro, 'Security, after a review.');
    expect(newest.groups.map((g) => g.title), ['Added', 'Fixed']);
    expect(newest.groups.first.items, const [
      ChangelogItem("**About Dishstash** (Settings → About): who made it, and **What's new** with every version."),
      ChangelogItem('Plain item with `code` in it.'),
    ]);
    expect(newest.groups.last.items, const [
      ChangelogItem('A fix.'),
      ChangelogItem('A point under it, that carries on.', nested: true),
      ChangelogItem('Another fix.'),
    ]);

    expect(versions[1].intro, '');
    expect(versions[1].groups.single.title, '');
    expect(versions[1].groups.single.items, const [ChangelogItem('An item with no group.')]);

    expect(versions[2].date, isNull);
    expect(versions[2].groups.single.items, const [ChangelogItem('Unclosed **bold stays plain')]);
  });

  test('bold runs, backticks dropped, an unclosed ** left plain', () {
    expect(changelogRuns('**Bold** then plain and **more**'), const [
      ChangelogRun('Bold', bold: true),
      ChangelogRun(' then plain and '),
      ChangelogRun('more', bold: true),
    ]);
    expect(changelogRuns('Set `TZ` here'), const [ChangelogRun('Set TZ here')]);
    expect(changelogRuns('Unclosed **bold'), const [ChangelogRun('Unclosed '), ChangelogRun('bold')]);
  });

  test('after an update: the versions since the one that was seen last', () {
    final all = [for (var n = 9; n >= 1; n--) ChangelogVersion('1.$n.0', null, '', const [])];
    List<String> since(String? seen, String now) => [for (final one in changesSince(all, seen, now)) one.version];
    expect(since('1.8.0', '1.9.0'), ['1.9.0']);
    expect(since('1.6.0', '1.9.0'), ['1.9.0', '1.8.0', '1.7.0']);
    expect(since('1.1.0', '1.9.0'), ['1.9.0', '1.8.0', '1.7.0', '1.6.0', '1.5.0']);
    expect(since(null, '1.9.0'), ['1.9.0']);
    expect(since('0.1.0', '1.9.0'), ['1.9.0']);
    expect(since('1.9.0', '1.9.0'), isEmpty);
    expect(since('1.9.0', '1.7.0'), isEmpty, reason: 'an older one was put back');
    expect(since('1.8.0', 'dev'), isEmpty);
  });

  test('dates read the way people say them', () {
    expect(changelogDate(DateTime(2026, 12, 19)), '19 Dec 2026');
    expect(changelogDate(DateTime(2027, 1, 3)), '3 Jan 2027');
  });

  test("the real changelog: its newest version is this app's version, and every version has a date and items", () {
    final versions = parseChangelog(File('../CHANGELOG.md').readAsStringSync());
    final pubspec = File('pubspec.yaml').readAsStringSync();
    final version = RegExp(r'^version:\s*([^+\s]+)', multiLine: true).firstMatch(pubspec)!.group(1);
    expect(versions.first.version, version, reason: 'add the new version to CHANGELOG.md');
    for (final entry in versions) {
      expect(entry.date, isNotNull, reason: '${entry.version} has a date');
      expect(entry.groups.expand((g) => g.items), isNotEmpty, reason: '${entry.version} lists what changed');
    }
  });
}
