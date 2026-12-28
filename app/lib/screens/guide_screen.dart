import 'dart:convert';

import 'package:flutter/gestures.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../native.dart';
import '../theme.dart';
import '../util/app_log.dart';
import '../util/guide.dart';
import '../widgets/common.dart';
import 'about_screen.dart' show guideUrl;

const _first = GuidePage(guideFirstPage, 'Start here', 'What Dishstash is, its two parts, and why to switch on an AI.');

const Map<String, IconData> _icons = {
  'Home': Icons.home_outlined,
  'Install-the-server': Icons.dns_outlined,
  'Install-the-app': Icons.phone_android_rounded,
  'Use-it-in-a-browser': Icons.computer_rounded,
  'Save-recipes': Icons.download_outlined,
  'Smart-import': Icons.auto_awesome_outlined,
  'Cook': Icons.soup_kitchen_outlined,
  'Groceries-meal-plan-and-folders': Icons.shopping_basket_outlined,
  'People': Icons.group_outlined,
  'Storage': Icons.cloud_outlined,
  'Backups': Icons.backup_outlined,
  'Logs-and-troubleshooting': Icons.receipt_long_outlined,
};

/// The guide's pages, read once from the copy the build bundles into the app.
Future<List<GuidePage>>? _kept;
List<GuidePage>? _ready;

Future<List<GuidePage>> _load(AssetBundle bundle) async {
  // read as bytes and decoded here: loadString hands files over 50 KB to a background isolate
  Future<String> read(String page) async {
    final data = await bundle.load('assets/guide/$page.md');
    return utf8.decode(data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes));
  }

  try {
    final home = await read(_first.page);
    return _ready = [
      GuidePage(_first.page, _first.title, _first.about, home),
      for (final page in guideContents(home)) GuidePage(page.page, page.title, page.about, await read(page.page)),
    ];
  } catch (e) {
    _kept = null; // tried again the next time
    AppLog.warning("The guide didn't load", details: '$e');
    rethrow;
  }
}

/// Opens a page of the guide, at one of its headings when [at] is given.
void openGuide(BuildContext context, String page, {String at = ''}) =>
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => GuidePageScreen(page: page, at: at)));

/// The question mark at the top of a screen: opens the guide where it explains that screen.
class GuideButton extends StatelessWidget {
  const GuideButton(this.page, {super.key});

  final String page;

  @override
  Widget build(BuildContext context) => IconButton(
    tooltip: 'How this works',
    onPressed: () => openGuide(context, page),
    icon: const Icon(Icons.help_outline_rounded),
  );
}

/// What a screen of the guide shows once its pages are read, with a way out when they can't be.
class _WithGuide extends StatefulWidget {
  const _WithGuide({required this.builder});

  final Widget Function(BuildContext context, List<GuidePage> pages) builder;

  @override
  State<_WithGuide> createState() => _WithGuideState();
}

class _WithGuideState extends State<_WithGuide> {
  Future<List<GuidePage>>? _pages;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _pages ??= _kept ??= _load(DefaultAssetBundle.of(context));
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<GuidePage>>(
      future: _pages,
      initialData: _ready, // read before: shown at once
      builder: (context, snapshot) {
        if (snapshot.hasData) return widget.builder(context, snapshot.data!);
        if (!snapshot.hasError) return const Center(child: CircularProgressIndicator());
        return Center(
          child: EmptyState(
            icon: Icons.menu_book_outlined,
            title: "The guide didn't load",
            message: 'The same guide is on GitHub.',
            action: FilledButton(onPressed: () => Native.openUrl(guideUrl), child: const Text('Open it on GitHub')),
          ),
        );
      },
    );
  }
}

/// Settings → Guide: everything Dishstash does, by topic, and a search through all of it.
class GuideScreen extends StatefulWidget {
  const GuideScreen({super.key});

  @override
  State<GuideScreen> createState() => _GuideScreenState();
}

class _GuideScreenState extends State<GuideScreen> {
  final _search = TextEditingController();
  List<GuidePart>? _parts;

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final muted = theme.colorScheme.onSurfaceVariant;
    return Scaffold(
      appBar: AppBar(title: Text('Guide', style: theme.textTheme.titleLarge)),
      body: _WithGuide(
        builder: (context, pages) {
          final asked = _search.text.trim();
          final found = asked.isEmpty ? null : searchGuide(_parts ??= pages.expand(guideParts).toList(), asked);
          return ListView(
            padding: const EdgeInsets.only(bottom: 32),
            keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
                child: TextField(
                  key: const ValueKey('guide-search'),
                  controller: _search,
                  onChanged: (_) => setState(() {}),
                  textInputAction: TextInputAction.search,
                  decoration: fieldDecoration(
                    context,
                    hint: 'Search the guide',
                    prefix: const Icon(Icons.search_rounded),
                    suffix: asked.isEmpty
                        ? null
                        : IconButton(
                            tooltip: 'Clear the search',
                            onPressed: () => setState(_search.clear),
                            icon: const Icon(Icons.close_rounded),
                          ),
                  ),
                ),
              ),
              if (found == null)
                for (final page in pages)
                  ListTile(
                    key: ValueKey('guide-${page.page}'),
                    contentPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 4),
                    leading: Icon(_icons[page.page] ?? Icons.menu_book_outlined),
                    title: Text(page.title, style: theme.textTheme.titleMedium),
                    subtitle: Text(page.about, maxLines: 2, overflow: TextOverflow.ellipsis),
                    onTap: () => openGuide(context, page.page),
                  )
              else if (found.isEmpty)
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 12, 20, 0),
                  child: Text('Nothing in the guide has “$asked”. Try one word.', style: theme.textTheme.bodyLarge?.copyWith(color: muted)),
                )
              else
                for (final part in found)
                  ListTile(
                    contentPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 4),
                    title: Text(part.heading.isEmpty ? part.title : part.heading, style: theme.textTheme.titleMedium),
                    subtitle: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        if (part.heading.isNotEmpty)
                          Text(
                            part.title,
                            style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.tertiary, fontWeight: FontWeight.w700),
                          ),
                        if (part.text.isNotEmpty) Text(part.text, style: theme.textTheme.bodySmall),
                      ],
                    ),
                    onTap: () => openGuide(context, part.page, at: part.at),
                  ),
            ],
          );
        },
      ),
    );
  }
}

/// One page of the guide.
class GuidePageScreen extends StatefulWidget {
  const GuidePageScreen({super.key, required this.page, this.at = ''});

  final String page;

  /// The heading to open it at.
  final String at;

  @override
  State<GuidePageScreen> createState() => _GuidePageScreenState();
}

class _GuidePageScreenState extends State<GuidePageScreen> {
  final Map<String, GlobalKey> _headings = {};
  List<GuidePiece>? _pieces;

  void _show(String at, {bool atOnce = false}) {
    final there = _headings[at]?.currentContext;
    if (there == null) return;
    Scrollable.ensureVisible(there, duration: atOnce ? Duration.zero : const Duration(milliseconds: 300), curve: Curves.easeOut);
  }

  List<GuidePiece> _read(GuidePage page) {
    final pieces = guidePieces(page.text);
    for (final heading in pieces.whereType<GuideHeading>()) {
      _headings[heading.id] = GlobalKey();
    }
    WidgetsBinding.instance.addPostFrameCallback((_) {
      AppLog.info('Read the guide: ${page.title}');
      if (mounted && widget.at.isNotEmpty) _show(widget.at, atOnce: true);
    });
    return pieces;
  }

  void _follow(String link) {
    final to = guideLeads(link, widget.page);
    if (to.url != null) {
      Native.openUrl(to.url!);
    } else if (to.page == widget.page) {
      _show(to.at);
    } else {
      openGuide(context, to.page, at: to.at);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text('Guide', style: theme.textTheme.titleLarge)),
      body: _WithGuide(
        builder: (context, pages) {
          final number = pages.indexWhere((page) => page.page == widget.page);
          if (number < 0) {
            return const Center(
              child: EmptyState(
                icon: Icons.menu_book_outlined,
                title: 'The guide has no such page',
                message: 'Settings → Guide lists every page there is.',
              ),
            );
          }
          final page = pages[number];
          final pieces = _pieces ??= _read(page);
          final headings = [
            for (final piece in pieces)
              if (piece is GuideHeading && piece.level == 2) piece,
          ];
          final next = number + 1 < pages.length ? pages[number + 1] : null;
          // all of it is laid out at once, so a heading further down can be gone to
          return SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 40),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(page.title, style: theme.textTheme.headlineMedium),
                const SizedBox(height: 16),
                if (headings.length > 2) ...[_OnThisPage(headings: headings, onPick: _show), const SizedBox(height: 16)],
                for (final piece in pieces) _Piece(piece, headingKey: piece is GuideHeading ? _headings[piece.id] : null, onLink: _follow),
                if (next != null) ...[
                  const SizedBox(height: 28),
                  Card(
                    margin: EdgeInsets.zero,
                    clipBehavior: Clip.antiAlias,
                    child: ListTile(
                      key: const ValueKey('guide-next'),
                      contentPadding: const EdgeInsets.fromLTRB(20, 8, 16, 8),
                      title: Text('Next', style: theme.textTheme.bodySmall),
                      subtitle: Text(next.title, style: theme.textTheme.titleMedium),
                      trailing: const Icon(Icons.arrow_forward_rounded),
                      onTap: () => Navigator.of(context).pushReplacement(MaterialPageRoute<void>(builder: (_) => GuidePageScreen(page: next.page))),
                    ),
                  ),
                ],
              ],
            ),
          );
        },
      ),
    );
  }
}

/// The page's headings, closed until they're wanted.
class _OnThisPage extends StatelessWidget {
  const _OnThisPage({required this.headings, required this.onPick});

  final List<GuideHeading> headings;
  final void Function(String at) onPick;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Material(
      color: theme.colorScheme.surfaceContainerLow,
      borderRadius: BorderRadius.circular(18),
      clipBehavior: Clip.antiAlias,
      child: ExpansionTile(
        key: const ValueKey('on-this-page'),
        shape: const Border(),
        collapsedShape: const Border(),
        iconColor: theme.colorScheme.onSurface,
        title: Text('On this page', style: theme.textTheme.titleMedium),
        children: [
          for (final heading in headings)
            ListTile(dense: true, title: Text(guidePlain(heading.text), style: theme.textTheme.bodyMedium), onTap: () => onPick(heading.id)),
          const SizedBox(height: 8),
        ],
      ),
    );
  }
}

class _Piece extends StatelessWidget {
  const _Piece(this.piece, {required this.onLink, this.headingKey});

  final GuidePiece piece;
  final GlobalKey? headingKey;
  final void Function(String link) onLink;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final body = theme.textTheme.bodyLarge;
    return switch (piece) {
      GuideHeading(:final level, :final text) => Padding(
        key: headingKey,
        padding: EdgeInsets.only(top: level > 2 ? 14 : 24, bottom: 12),
        child: Semantics(
          header: true,
          child: Text(guidePlain(text), style: level > 2 ? theme.textTheme.titleLarge?.copyWith(fontSize: 18) : theme.textTheme.headlineSmall),
        ),
      ),
      GuideParagraph(:final text) => Padding(padding: const EdgeInsets.only(bottom: 14), child: _Line(text, style: body, onLink: onLink)),
      GuideQuote(:final text) => Container(
        margin: const EdgeInsets.only(bottom: 16),
        padding: const EdgeInsets.fromLTRB(18, 14, 18, 14),
        decoration: BoxDecoration(color: scheme.primaryContainer, borderRadius: BorderRadius.circular(18)),
        child: _Line(text, style: body?.copyWith(color: scheme.onPrimaryContainer), linkColor: scheme.onPrimaryContainer, onLink: onLink),
      ),
      GuideCode(:final text) => _Code(text),
      GuideList(:final items) => Padding(
        padding: const EdgeInsets.only(bottom: 6),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [for (final item in items) _Item(item, style: body, onLink: onLink)],
        ),
      ),
      GuideTable(:final head, :final rows) => Padding(
        padding: const EdgeInsets.only(bottom: 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [for (final row in rows) _Row(head: head, row: row, onLink: onLink)],
        ),
      ),
      GuidePictures(:final pictures) => _Pictures(pictures),
    };
  }
}

/// A table's row, which on a phone reads as a small entry: its name, then what there is to say.
class _Row extends StatelessWidget {
  const _Row({required this.head, required this.row, required this.onLink});

  final List<String> head;
  final List<String> row;
  final void Function(String link) onLink;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 12),
      decoration: BoxDecoration(border: Border(top: BorderSide(color: theme.colorScheme.outlineVariant))),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _Line(row.first, style: theme.textTheme.titleMedium, onLink: onLink),
          for (var i = 1; i < row.length; i++)
            if (row[i].isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: _Line(
                  row[i],
                  before: row.length > 2 && i < head.length ? '${guidePlain(head[i])}: ' : '',
                  style: theme.textTheme.bodyMedium,
                  onLink: onLink,
                ),
              ),
        ],
      ),
    );
  }
}

class _Item extends StatelessWidget {
  const _Item(this.item, {required this.style, required this.onLink});

  final GuideItem item;
  final TextStyle? style;
  final void Function(String link) onLink;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: EdgeInsets.only(left: item.under ? 38 : 0, bottom: 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (item.number.isNotEmpty)
            Container(
              width: 26,
              height: 26,
              margin: const EdgeInsets.only(right: 12),
              alignment: Alignment.center,
              decoration: BoxDecoration(color: scheme.primaryContainer, shape: BoxShape.circle),
              child: Text(
                item.number,
                textScaler: TextScaler.noScaling,
                style: TextStyle(fontFamily: titleFont, fontSize: 14, height: 1, fontWeight: FontWeight.w800, color: scheme.onPrimaryContainer),
              ),
            )
          else
            Container(
              width: 7,
              height: 7,
              margin: const EdgeInsets.fromLTRB(4, 9, 12, 0),
              decoration: item.under
                  ? BoxDecoration(border: Border.all(color: scheme.primary, width: 1.5), shape: BoxShape.circle)
                  : BoxDecoration(color: scheme.primary, shape: BoxShape.circle),
            ),
          Expanded(child: _Line(item.text, style: style, onLink: onLink)),
        ],
      ),
    );
  }
}

/// A line's text with its links.
class _Line extends StatefulWidget {
  const _Line(this.text, {required this.style, required this.onLink, this.before = '', this.linkColor});

  final String text;

  /// What the text is about, quietly in front of it.
  final String before;
  final TextStyle? style;
  final Color? linkColor;
  final void Function(String link) onLink;

  @override
  State<_Line> createState() => _LineState();
}

class _LineState extends State<_Line> {
  late final List<GuideRun> _runs = guideRuns(widget.text);
  late final List<TapGestureRecognizer?> _taps = [
    for (final run in _runs) run.link == null ? null : (TapGestureRecognizer()..onTap = () => widget.onLink(run.link!)),
  ];

  @override
  void dispose() {
    for (final tap in _taps) {
      tap?.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Text.rich(
      TextSpan(
        children: [
          if (widget.before.isNotEmpty) TextSpan(text: widget.before, style: TextStyle(color: scheme.onSurfaceVariant)),
          for (final (i, run) in _runs.indexed)
            TextSpan(
              text: run.text,
              recognizer: _taps[i],
              style: TextStyle(
                fontWeight: run.bold || run.code ? FontWeight.w700 : null,
                fontStyle: run.italic ? FontStyle.italic : null,
                color: run.link == null ? null : widget.linkColor ?? scheme.tertiary,
                decoration: run.link == null ? null : TextDecoration.underline,
                backgroundColor: run.code ? scheme.surfaceContainerLow : null,
              ),
            ),
        ],
      ),
      style: widget.style,
    );
  }
}

class _Code extends StatelessWidget {
  const _Code(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.fromLTRB(16, 4, 4, 16),
      decoration: BoxDecoration(color: scheme.surfaceContainerLow, borderRadius: BorderRadius.circular(18)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Align(
            alignment: Alignment.centerRight,
            child: TextButton.icon(
              onPressed: () async {
                await Clipboard.setData(ClipboardData(text: text));
                if (context.mounted) showMessage(context, 'Copied.');
              },
              icon: const Icon(Icons.copy_rounded, size: 18),
              label: const Text('Copy'),
            ),
          ),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Text(text, style: TextStyle(fontFamily: 'monospace', fontSize: 13.5, height: 1.6, color: scheme.onSurface)),
          ),
        ],
      ),
    );
  }
}

class _Pictures extends StatelessWidget {
  const _Pictures(this.pictures);

  final List<GuidePicture> pictures;

  @override
  Widget build(BuildContext context) {
    if (pictures.length == 1 && !pictures.first.isScreen) {
      return Padding(
        padding: const EdgeInsets.only(bottom: 18),
        child: AspectRatio(aspectRatio: pictures.first.shape, child: _Picture(pictures.first)),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(bottom: 18),
      child: SizedBox(
        height: 400,
        child: ListView.separated(
          scrollDirection: Axis.horizontal,
          itemCount: pictures.length,
          separatorBuilder: (_, _) => const SizedBox(width: 14),
          itemBuilder: (context, i) => AspectRatio(aspectRatio: pictures[i].shape, child: _Picture(pictures[i])),
        ),
      ),
    );
  }
}

/// A picture from the guide on GitHub. Without internet its words stand in its place.
class _Picture extends StatelessWidget {
  const _Picture(this.picture);

  final GuidePicture picture;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final muted = theme.colorScheme.onSurfaceVariant;
    return ClipRRect(
      borderRadius: BorderRadius.circular(20),
      child: ColoredBox(
        color: theme.colorScheme.surfaceContainerLow,
        child: Image(
          image: NetImage.debugImageProvider?.call(picture.src) ?? NetworkImage(picture.src),
          fit: BoxFit.contain,
          semanticLabel: picture.alt,
          errorBuilder: (context, error, stack) => Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(Icons.wifi_off_rounded, color: muted),
                const SizedBox(height: 10),
                Text(picture.alt, textAlign: TextAlign.center, style: theme.textTheme.bodySmall),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
