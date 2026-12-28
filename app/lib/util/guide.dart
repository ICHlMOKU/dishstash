/// The guide (wiki/*.md in the repository, bundled into the app by the build) read into pieces to draw, and the search
/// through it. The web page reads the same files with the same rules (server/app/web/logic/guide.js); both are tested
/// with test/guide_sample.md.
library;

/// One run of a line's text and how it looks.
class GuideRun {
  const GuideRun(this.text, {this.bold = false, this.italic = false, this.code = false, this.link});

  final String text;
  final bool bold;
  final bool italic;
  final bool code;
  final String? link;
}

final RegExp _inline = RegExp(r'`([^`]+)`|\[((?:[^\[\]])+)\]\(([^)\s]+)\)|\*\*(.+?)\*\*(?!\*)|\*([^*\s][^*]*)\*');

/// A line's text as runs of plain, **bold**, *italic*, `code` and [links](to).
List<GuideRun> guideRuns(String text, {bool bold = false, bool italic = false, String? link}) {
  final out = <GuideRun>[];
  void add(String part, {bool code = false}) => out.add(GuideRun(part, bold: bold, italic: italic, code: code, link: link));
  var rest = text;
  while (rest.isNotEmpty) {
    final found = _inline.firstMatch(rest);
    if (found == null) break;
    if (found.start > 0) add(rest.substring(0, found.start));
    if (found.group(1) != null) {
      add(found.group(1)!, code: true);
    } else if (found.group(2) != null) {
      out.addAll(guideRuns(found.group(2)!, bold: bold, italic: italic, link: found.group(3)));
    } else if (found.group(4) != null) {
      out.addAll(guideRuns(found.group(4)!, bold: true, italic: italic, link: link));
    } else {
      out.addAll(guideRuns(found.group(5)!, bold: bold, italic: true, link: link));
    }
    rest = rest.substring(found.end);
  }
  if (rest.isNotEmpty) add(rest);
  return out;
}

/// A line without its marks.
String guidePlain(String text) => guideRuns(text).map((run) => run.text).join();

/// The address of a heading in its page, the way GitHub makes it: "Google Drive, Dropbox" is "google-drive-dropbox".
String guideHeadingId(String text) => guidePlain(text)
    .toLowerCase()
    .replaceAll(RegExp(r'[^\p{L}\p{N}\s_-]', unicode: true), '')
    .trim()
    .replaceAll(RegExp(r'\s'), '-');

/// A piece of a page.
sealed class GuidePiece {
  const GuidePiece();
}

class GuideHeading extends GuidePiece {
  GuideHeading(this.level, this.text) : id = guideHeadingId(text);

  final int level;
  final String text;
  final String id;
}

class GuideParagraph extends GuidePiece {
  const GuideParagraph(this.text);

  final String text;
}

class GuideQuote extends GuidePiece {
  const GuideQuote(this.text);

  final String text;
}

class GuideCode extends GuidePiece {
  const GuideCode(this.text);

  final String text;
}

class GuideList extends GuidePiece {
  const GuideList(this.items);

  final List<GuideItem> items;
}

class GuideItem {
  const GuideItem(this.text, {this.number = '', this.under = false});

  final String text;

  /// "3" for a step, empty for a point.
  final String number;

  /// A point under the item above it.
  final bool under;
}

class GuideTable extends GuidePiece {
  const GuideTable(this.head, this.rows);

  final List<String> head;
  final List<List<String>> rows;
}

class GuidePictures extends GuidePiece {
  const GuidePictures(this.pictures);

  final List<GuidePicture> pictures;
}

class GuidePicture {
  const GuidePicture(this.src, this.alt, this.width);

  final String src;
  final String alt;

  /// "40%" for a phone's screen beside others, "720" for a drawing.
  final String width;

  bool get isScreen => width.endsWith('%');

  /// How wide it is for its height, known before it's there so nothing jumps.
  double get shape {
    if (src.contains('/framed/')) return 633 / 1200;
    return switch (src.split('/').last) {
      'how-it-works.png' => 1600 / 2450,
      'in-the-browser.webp' => 2000 / 1420,
      'on-an-iphone.webp' => 2000 / 1040,
      _ => 1.6,
    };
  }
}

final RegExp _headingLine = RegExp(r'^(#{1,6})\s+(.+)$');
final RegExp _itemLine = RegExp(r'^(\s*)(?:[-*]|(\d+)\.)\s+(.*)$');
final RegExp _tableRule = RegExp(r'^\|[\s:|-]+\|$');
final RegExp _picture = RegExp('<img [^>]*>');

List<String> _cells(String line) => line
    .replaceFirst(RegExp(r'^\|'), '')
    .replaceFirst(RegExp(r'\|$'), '')
    .split(RegExp(r'(?<!\\)\|'))
    .map((cell) => cell.trim().replaceAll(r'\|', '|'))
    .toList();

String _part(String tag, String name) => RegExp('$name="([^"]*)"').firstMatch(tag)?.group(1) ?? '';

/// A page as pieces, in their order.
List<GuidePiece> guidePieces(String text) {
  final out = <GuidePiece>[];
  // the piece the next line may belong to: its text or items are still being read
  GuidePiece? open;
  String? fence; // the spaces in front of the code that's being read
  final code = <String>[];

  void start(GuidePiece piece) {
    out.add(piece);
    open = piece;
  }

  /// The open piece with one more line.
  void goOn(GuidePiece longer) {
    out[out.length - 1] = longer;
    open = longer;
  }

  for (final raw in text.split('\n')) {
    final line = raw.trimRight();
    final words = line.trim();
    if (fence != null) {
      if (words == '```') {
        out.add(GuideCode(code.join('\n')));
        code.clear();
        fence = null;
      } else {
        code.add(line.startsWith(fence) ? line.substring(fence.length) : line);
      }
      continue;
    }
    if (words.startsWith('```')) {
      fence = line.substring(0, line.length - line.trimLeft().length);
      open = null;
      continue;
    }
    if (words.isEmpty || words == '<p>' || words == '</p>') {
      open = null;
      continue;
    }
    final heading = _headingLine.firstMatch(line);
    if (heading != null) {
      out.add(GuideHeading(heading.group(1)!.length, heading.group(2)!));
      open = null;
      continue;
    }
    final now = open;
    if (words.startsWith('<img ')) {
      final pictures = [
        for (final tag in _picture.allMatches(words))
          GuidePicture(_part(tag.group(0)!, 'src'), _part(tag.group(0)!, 'alt'), _part(tag.group(0)!, 'width')),
      ];
      now is GuidePictures ? now.pictures.addAll(pictures) : start(GuidePictures(pictures));
      continue;
    }
    if (words.startsWith('|')) {
      if (now is! GuideTable) {
        start(GuideTable(_cells(words), []));
      } else if (!_tableRule.hasMatch(words)) {
        now.rows.add(_cells(words));
      }
      continue;
    }
    if (words.startsWith('>')) {
      final said = words.replaceFirst(RegExp(r'^>\s?'), '');
      now is GuideQuote ? goOn(GuideQuote('${now.text}\n$said')) : start(GuideQuote(said));
      continue;
    }
    final item = _itemLine.firstMatch(line);
    if (item != null) {
      final under = item.group(1)!.length >= 2 && now is GuideList;
      final read = GuideItem(item.group(3)!, number: item.group(2) ?? '', under: under);
      now is GuideList ? now.items.add(read) : start(GuideList([read]));
      continue;
    }
    if (now is GuideList) {
      final last = now.items.removeLast();
      now.items.add(GuideItem('${last.text}\n$words', number: last.number, under: last.under));
    } else if (now is GuideParagraph) {
      goOn(GuideParagraph('${now.text}\n$words'));
    } else {
      start(GuideParagraph(words));
    }
  }
  return out;
}

/// Where a link leads: to [page] and [at] inside the guide, or to [url] outside it.
class GuideTarget {
  const GuideTarget({this.page = '', this.at = '', this.url});

  final String page;
  final String at;
  final String? url;
}

GuideTarget guideLeads(String link, String page) {
  if (RegExp(r'^[a-z][a-z+.-]*:', caseSensitive: false).hasMatch(link)) return GuideTarget(url: link);
  final parts = link.split('#');
  return GuideTarget(page: parts.first.isEmpty ? page : parts.first, at: parts.length > 1 ? parts[1] : '');
}

/// A page of the guide.
class GuidePage {
  const GuidePage(this.page, this.title, this.about, [this.text = '']);

  /// Its file's name: "Smart-import".
  final String page;
  final String title;
  final String about;
  final String text;
}

const String guideFirstPage = 'Home';

final RegExp _listed = RegExp(r'^\[([^\]]+)\]\(([\w-]+)\):\s*(.*)$', dotAll: true);

/// The guide's pages in their order, from the numbered list on its first page.
List<GuidePage> guideContents(String home) {
  final out = <GuidePage>[];
  for (final list in guidePieces(home).whereType<GuideList>()) {
    for (final item in list.items) {
      final found = item.number.isEmpty ? null : _listed.firstMatch(item.text);
      if (found == null) continue;
      final about = guidePlain(found.group(3)!);
      out.add(GuidePage(found.group(2)!, found.group(1)!, about.isEmpty ? about : about[0].toUpperCase() + about.substring(1)));
    }
  }
  return out;
}

/// A part of a page under one heading: what the search goes through, and what it finds.
class GuidePart {
  const GuidePart({required this.page, required this.title, this.heading = '', this.at = '', this.text = ''});

  final String page;
  final String title;
  final String heading;
  final String at;
  final String text;

  GuidePart withText(String text) => GuidePart(page: page, title: title, heading: heading, at: at, text: text);
}

String _said(GuidePiece piece) => switch (piece) {
  GuideList(:final items) => items.map((item) => guidePlain(item.text)).join(' '),
  GuideTable(:final rows) => rows.map((row) => row.map(guidePlain).join(' ')).join(' '),
  GuideParagraph(:final text) || GuideQuote(:final text) => guidePlain(text),
  GuideCode(:final text) => text,
  GuideHeading() || GuidePictures() => '',
};

/// A page as the parts the search goes through, one for each heading.
List<GuidePart> guideParts(GuidePage page) {
  final out = [GuidePart(page: page.page, title: page.title)];
  for (final piece in guidePieces(page.text)) {
    if (piece is GuideHeading) {
      out.add(GuidePart(page: page.page, title: page.title, heading: guidePlain(piece.text), at: piece.id));
    } else {
      final last = out.removeLast();
      out.add(last.withText('${last.text} ${_said(piece)}'.replaceAll(RegExp(r'\s+'), ' ').trim()));
    }
  }
  return out.where((part) => part.heading.isNotEmpty || part.text.isNotEmpty).toList();
}

/// The words around the first one that was looked for.
String _around(String text, List<String> words) {
  final low = text.toLowerCase();
  final places = words.map(low.indexOf).where((at) => at >= 0);
  final first = places.isEmpty ? 0 : places.reduce((a, b) => a < b ? a : b);
  var from = first > 40 ? first - 40 : 0;
  if (from > 0) {
    final space = text.indexOf(' ', from);
    if (space >= 0) from = space + 1;
  }
  if (from > first) from = first;
  var to = from + 130 < text.length ? from + 130 : text.length;
  if (to < text.length) {
    final space = text.lastIndexOf(' ', to);
    to = space > first + 1 ? space : first + 1;
  }
  return '${from > 0 ? '…' : ''}${text.substring(from, to)}${to < text.length ? '…' : ''}';
}

/// The parts that have every word: a page named after it first, then headings that are.
List<GuidePart> searchGuide(List<GuidePart> parts, String asked) {
  final words = [
    for (final word in asked.toLowerCase().split(RegExp(r'[^\p{L}\p{N}]+', unicode: true)))
      if (word.isNotEmpty) word.length > 3 && word.endsWith('s') ? word.substring(0, word.length - 1) : word,
  ];
  if (words.isEmpty) return const [];
  bool has(String text) {
    final low = text.toLowerCase();
    return words.every(low.contains);
  }

  final ranked = <List<GuidePart>>[[], [], [], []];
  for (final part in parts) {
    if (!has('${part.title} ${part.heading} ${part.text}')) continue;
    final rank = has(part.title) && part.heading.isEmpty
        ? 0
        : has(part.heading)
        ? 1
        : has('${part.title} ${part.heading}')
        ? 2
        : 3;
    ranked[rank].add(part.withText(_around(part.text, words)));
  }
  return ranked.expand((some) => some).take(30).toList();
}
