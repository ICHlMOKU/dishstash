import 'dart:convert';
import 'dart:io';

import 'package:dishstash/util/guide.dart';
import 'package:flutter_test/flutter_test.dart';

// The same example and the same answers as the web page (server/tests/web/guide.mjs).
final String _sample = File('test/guide_sample.md').readAsStringSync();
final Map<String, dynamic> _wanted = jsonDecode(File('test/guide_sample.json').readAsStringSync()) as Map<String, dynamic>;

Map<String, Object> _piece(GuidePiece piece) => switch (piece) {
  GuideHeading(:final level, :final text, :final id) => {'kind': 'heading', 'level': level, 'text': text, 'id': id},
  GuideParagraph(:final text) => {'kind': 'paragraph', 'text': text},
  GuideQuote(:final text) => {'kind': 'quote', 'text': text},
  GuideCode(:final text) => {'kind': 'code', 'text': text},
  GuideList(:final items) => {
    'kind': 'list',
    'items': [for (final item in items) {'number': item.number, 'depth': item.under ? 1 : 0, 'text': item.text}],
  },
  GuideTable(:final head, :final rows) => {'kind': 'table', 'head': head, 'rows': rows},
  GuidePictures(:final pictures) => {
    'kind': 'pictures',
    'pictures': [for (final one in pictures) {'src': one.src, 'alt': one.alt, 'width': one.width}],
  },
};

Map<String, Object> _run(GuideRun run) => {
  'text': run.text,
  if (run.bold) 'bold': true,
  if (run.italic) 'italic': true,
  if (run.code) 'code': true,
  if (run.link != null) 'link': run.link!,
};

Map<String, Object> _part(GuidePart part) =>
    {'page': part.page, 'title': part.title, 'heading': part.heading, 'at': part.at, 'text': part.text};

void main() {
  test('the pieces of a page', () => expect(guidePieces(_sample).map(_piece).toList(), _wanted['blocks']));

  test('bold, italic, code and links', () {
    (_wanted['runs'] as Map<String, dynamic>).forEach((text, runs) => expect(guideRuns(text).map(_run).toList(), runs, reason: text));
  });

  test('the list of pages', () {
    expect([for (final page in guideContents(_sample)) {'page': page.page, 'title': page.title, 'about': page.about}], _wanted['contents']);
  });

  test('where links lead', () {
    (_wanted['leads'] as Map<String, dynamic>).forEach((link, to) {
      final got = guideLeads(link, 'Home');
      expect(got.url == null ? {'page': got.page, 'at': got.at} : {'url': got.url}, to, reason: link);
    });
  });

  test('the search', () {
    final parts = guideParts(GuidePage('Home', 'Start here', '', _sample));
    expect(parts.map(_part).toList(), _wanted['sections']);
    (_wanted['search'] as Map<String, dynamic>).forEach((asked, found) {
      expect(searchGuide(parts, asked).map(_part).toList(), found, reason: asked);
    });
  });

  test('the real guide: every page is there, and every link leads somewhere', () {
    final home = File('../wiki/Home.md').readAsStringSync();
    final names = [guideFirstPage, for (final page in guideContents(home)) page.page];
    expect(names.length, greaterThanOrEqualTo(12));
    final pages = {for (final name in names) name: guidePieces(File('../wiki/$name.md').readAsStringSync())};
    final headings = {
      for (final MapEntry(:key, :value) in pages.entries) key: value.whereType<GuideHeading>().map((heading) => heading.id).toSet(),
    };
    for (final MapEntry(:key, :value) in pages.entries) {
      for (final piece in value) {
        final lines = switch (piece) {
          GuideParagraph(:final text) || GuideQuote(:final text) => [text],
          GuideList(:final items) => [for (final item in items) item.text],
          GuideTable(:final rows) => [for (final row in rows) ...row],
          _ => const <String>[],
        };
        for (final run in lines.expand(guideRuns)) {
          if (run.link == null) continue;
          final to = guideLeads(run.link!, key);
          if (to.url != null) continue;
          expect(headings.keys, contains(to.page), reason: '$key: ${run.link}');
          if (to.at.isNotEmpty) expect(headings[to.page], contains(to.at), reason: '$key: ${run.link}');
        }
      }
    }
  });
}
