import 'dart:async';
import 'dart:math';

import 'package:material_ui/material_ui.dart';

import '../state/app_state.dart';
import '../util/usage.dart';
import '../widgets/common.dart';
import 'guide_screen.dart';

/// Settings → AI usage: how much AI you used and on what. The admin also sees everyone's.
class UsageScreen extends StatefulWidget {
  const UsageScreen({super.key, this.person});

  /// Whose, when the admin comes from People; otherwise your own, and for the admin everyone's.
  final int? person;

  @override
  State<UsageScreen> createState() => _UsageScreenState();
}

const _icons = {
  'recipe': Icons.menu_book_outlined,
  'nutrition': Icons.pie_chart_outline,
  'translate': Icons.translate,
  'subtitles': Icons.subtitles_outlined,
  'moments': Icons.movie_outlined,
  'aloud': Icons.volume_up_outlined,
  'question': Icons.contact_support_outlined,
  'cheaper': Icons.savings_outlined,
  'week': Icons.calendar_month_outlined,
  'sorting': Icons.sell_outlined,
  'earlier': Icons.schedule,
};

class _UsageScreenState extends State<UsageScreen> {
  int _days = 30, _asked = 0;
  late int? _who = widget.person; // null: everyone for the admin, you for anybody else
  Map<String, dynamic>? _data;
  List<Map<String, dynamic>> _people = const [];
  Object? _problem;
  int? _picked;

  AppState get _state => AppScope.read(context);
  bool get _admin => _state.user?.isAdmin == true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    final asked = ++_asked;
    final api = _state.api;
    try {
      if (_admin && _people.isEmpty) {
        final all = await api.get('/api/ai-usage?days=90&everyone=true') as Map;
        _people = _maps(all['people']);
      }
      final of = !_admin ? '' : _who == null ? '&everyone=true' : '&person=$_who';
      final data = await api.get('/api/ai-usage?days=$_days$of');
      if (!mounted || asked != _asked) return; // something else was picked meanwhile
      setState(() {
        _data = Map<String, dynamic>.from(data as Map);
        _problem = null;
        _picked = null;
      });
    } catch (e) {
      if (mounted && asked == _asked) setState(() => _problem = e);
    }
  }

  void _show({int? days, int? who, bool everyone = false}) {
    setState(() {
      _days = days ?? _days;
      _who = everyone ? null : who ?? _who;
    });
    unawaited(_load());
  }

  static List<Map<String, dynamic>> _maps(Object? list) =>
      [for (final item in list is List ? list : const <Object?>[]) if (item is Map) Map<String, dynamic>.from(item)];

  static int _int(Object? value) => value is num ? value.toInt() : 0;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final data = _data;
    return Scaffold(
      appBar: AppBar(title: Text('AI usage', style: theme.textTheme.titleLarge), actions: const [GuideButton('Smart-import')]),
      body: data != null
          ? _page(theme, data)
          : _problem != null
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(32),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text('$_problem', textAlign: TextAlign.center),
                        const SizedBox(height: 12),
                        FilledButton(onPressed: _load, child: const Text('Try again')),
                      ],
                    ),
                  ),
                )
              : const Center(child: CircularProgressIndicator()),
    );
  }

  Widget _page(ThemeData theme, Map<String, dynamic> data) {
    final me = _state.user?.id;
    final days = [
      for (final day in _maps(data['days'])) (DateTime.tryParse('${day['day']}') ?? DateTime(2027), _int(day['uses'])),
    ];
    final total = _int(data['total']);
    final what = _maps(data['what']), ais = _maps(data['ais']);
    final people = [for (final p in _maps(data['people'])) if (_int(p['uses']) > 0) p];
    final most = what.fold(1, (m, w) => max(m, _int(w['uses'])));
    final chips = [..._people]..sort((a, b) => (b['id'] == me ? 1 : 0) - (a['id'] == me ? 1 : 0));
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 4, 20, 40),
      children: [
        if (_people.length > 1) ...[
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            clipBehavior: Clip.none,
            child: Row(
              children: [
                for (final (label, id) in [('Everyone', null), for (final p in chips) (p['id'] == me ? 'You' : '${p['name']}', _int(p['id']))])
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      key: ValueKey('usage-of-${id ?? 'all'}'),
                      showCheckmark: false,
                      label: Text(label),
                      selected: _who == id,
                      onSelected: (_) => _show(who: id, everyone: id == null),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 14),
        ],
        _Today(data: data, you: data['id'] == me),
        const SizedBox(height: 28),
        Text.rich(
          TextSpan(
            text: countUses(total),
            style: theme.textTheme.headlineSmall,
            children: [TextSpan(text: '  in ${days.length} days', style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant))],
          ),
        ),
        Text(usageChanged(total, data['before'] is num ? _int(data['before']) : null, days.length), style: theme.textTheme.bodySmall),
        const SizedBox(height: 12),
        SegmentedButton<int>(
          key: const ValueKey('usage-days'),
          showSelectedIcon: false,
          segments: const [
            ButtonSegment(value: 7, label: Text('7 days')),
            ButtonSegment(value: 30, label: Text('30 days')),
            ButtonSegment(value: 90, label: Text('90 days')),
          ],
          selected: {_days},
          onSelectionChanged: (picked) => _show(days: picked.first),
        ),
        const SizedBox(height: 16),
        if (total == 0)
          Text('Nothing used AI in this time. Save a recipe or translate one, and it shows up here.', style: theme.textTheme.bodyMedium)
        else
          _Chart(bars: usageBars(days), weekly: days.length > 31, picked: _picked, onPick: (i) => setState(() => _picked = i)),
        if (what.isNotEmpty) ...[
          const _Heading('What it went on'),
          for (final w in what)
            _Line(
              icon: _icons['${w['kind']}'] ?? Icons.auto_awesome_outlined,
              label: '${w['label']}',
              uses: _int(w['uses']),
              most: most,
              quiet: w['kind'] == 'earlier',
            ),
        ],
        if (people.isNotEmpty) ...[
          const _Heading('Who used it'),
          for (final p in people)
            _Line(
              icon: Icons.person_outline,
              label: p['id'] == me ? '${p['name']} (you)' : '${p['name']}',
              uses: _int(p['uses']),
              most: _int(people.first['uses']),
              onTap: () => _show(who: _int(p['id'])),
            ),
        ],
        if (ais.isNotEmpty) ...[
          const _Heading('Which AI answered'),
          for (final ai in ais) _Ai(ai),
        ],
        const SizedBox(height: 24),
        Text(
          'One use is one recipe read, one translation, one nutrition estimate and so on; an AI can need several answers for it. '
          'When an AI fails, the use is given back.',
          style: theme.textTheme.bodySmall,
        ),
      ],
    );
  }
}

/// Today, in Dishstash's own bowl: it empties as the day's uses go.
class _Today extends StatelessWidget {
  const _Today({required this.data, required this.you});

  final Map<String, dynamic> data;
  final bool you;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final ink = theme.colorScheme.onPrimaryContainer;
    final today = _UsageScreenState._int(data['today']);
    final limit = data['limit'] is num ? _UsageScreenState._int(data['limit']) : null, left = _UsageScreenState._int(data['left']);
    final (big, small) = data['people'] != null
        ? ('$today today', 'Everyone together')
        : limit != null
            ? (left > 0 ? '$left left today' : 'Used up for today', '$today of $limit used. It starts again at midnight.')
            : (
                '$today today',
                data['source'] == 'own'
                    ? (you ? 'You use your own keys, so there is no limit' : 'Uses their own keys, so there is no limit')
                    : data['allowed'] == false
                        ? (you ? 'The admin turned off their AI for you' : 'Your AI is off for them')
                        : 'No daily limit',
              );
    return Card(
      margin: EdgeInsets.zero,
      color: theme.colorScheme.primaryContainer,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 18, 20, 18),
        child: Row(
          children: [
            TweenAnimationBuilder<double>(
              tween: Tween(end: limit == null ? 1 : left / max(1, limit)),
              duration: const Duration(milliseconds: 500),
              curve: Curves.easeOutCubic,
              builder: (context, full, _) => CustomPaint(
                size: const Size(108, 97),
                painter: _Bowl(full: full, line: ink, soup: theme.colorScheme.primary, inside: theme.colorScheme.surfaceContainerLowest),
              ),
            ),
            const SizedBox(width: 20),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(big, style: theme.textTheme.headlineMedium?.copyWith(color: ink)),
                  const SizedBox(height: 4),
                  Text(small, style: theme.textTheme.bodyMedium?.copyWith(color: ink)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Bowl extends CustomPainter {
  const _Bowl({required this.full, required this.line, required this.soup, required this.inside});

  final double full;
  final Color line, soup, inside;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 120);
    final bowl = Path()
      ..moveTo(8, 44)
      ..lineTo(112, 44)
      ..cubicTo(112, 76, 90, 94, 60, 94)
      ..cubicTo(30, 94, 8, 76, 8, 44)
      ..close();
    Paint stroke(Color color, double width) => Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = width
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    canvas.drawPath(bowl, Paint()..color = inside);
    if (full > 0) {
      canvas
        ..save()
        ..clipPath(bowl)
        ..drawRect(Rect.fromLTRB(0, 46 + (1 - full.clamp(0.0, 1.0)) * 46, 120, 100), Paint()..color = soup)
        ..restore();
      for (final (x, rise) in const [(42.0, 19.0), (60.0, 24.0), (78.0, 19.0)]) {
        canvas.drawPath(
          Path()
            ..moveTo(x, 32)
            ..cubicTo(x - 6, 32 - rise * .35, x + 6, 32 - rise * .6, x, 32 - rise),
          stroke(soup, 4.5),
        );
      }
    }
    canvas
      ..drawPath(bowl, stroke(line, 5))
      ..drawLine(const Offset(42, 101), const Offset(78, 101), stroke(line, 5));
  }

  @override
  bool shouldRepaint(_Bowl old) => old.full != full || old.line != line || old.soup != soup || old.inside != inside;
}

class _Chart extends StatelessWidget {
  const _Chart({required this.bars, required this.weekly, required this.picked, required this.onPick});

  final List<UsageBar> bars;
  final bool weekly;
  final int? picked;
  final ValueChanged<int> onPick;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final small = theme.textTheme.bodySmall;
    final most = bars.fold(1, (m, b) => max(m, b.uses));
    final at = picked == null || picked! >= bars.length ? null : bars[picked!];
    final line = BorderSide(color: theme.colorScheme.outlineVariant);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text.rich(
          TextSpan(
            style: small,
            children: at == null
                ? [TextSpan(text: 'Most in a ${weekly ? 'week' : 'day'}: '), TextSpan(text: '$most', style: theme.textTheme.titleSmall)]
                : [TextSpan(text: countUses(at.uses), style: theme.textTheme.titleSmall), TextSpan(text: ' ${at.name}')],
          ),
          key: const ValueKey('usage-said'),
        ),
        const SizedBox(height: 8),
        LayoutBuilder(
          builder: (context, room) {
            void pick(Offset where) => onPick((where.dx / room.maxWidth * bars.length).floor().clamp(0, bars.length - 1));
            return GestureDetector(
              key: const ValueKey('usage-chart'),
              behavior: HitTestBehavior.opaque,
              onTapDown: (d) => pick(d.localPosition),
              onHorizontalDragUpdate: (d) => pick(d.localPosition),
              child: Container(
                height: 150,
                decoration: BoxDecoration(border: Border(top: line, bottom: line.copyWith(width: 2))),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    for (final (i, bar) in bars.indexed)
                      Expanded(
                        child: Semantics(
                          label: '${countUses(bar.uses)} ${bar.name}',
                          child: FractionallySizedBox(
                            alignment: Alignment.bottomCenter,
                            heightFactor: bar.uses / most,
                            child: Center(
                              child: Container(
                                margin: const EdgeInsets.symmetric(horizontal: 1),
                                constraints: const BoxConstraints(maxWidth: 26),
                                decoration: BoxDecoration(
                                  color: theme.colorScheme.tertiary.withValues(alpha: at == null || i == picked ? 1 : .4),
                                  borderRadius: const BorderRadius.vertical(top: Radius.circular(4)),
                                ),
                              ),
                            ),
                          ),
                        ),
                      ),
                  ],
                ),
              ),
            );
          },
        ),
        const SizedBox(height: 6),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(bars.first.tick, style: small),
            Text(bars[(bars.length - 1) ~/ 2].tick, style: small),
            Text(weekly ? 'This week' : 'Today', style: small),
          ],
        ),
      ],
    );
  }
}

class _Line extends StatelessWidget {
  const _Line({required this.icon, required this.label, required this.uses, required this.most, this.quiet = false, this.onTap});

  final IconData icon;
  final String label;
  final int uses, most;
  final bool quiet;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return MergeSemantics(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 9),
          child: Row(
            children: [
              Icon(icon, size: 22),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  children: [
                    Row(
                      children: [
                        Expanded(child: Text(label, style: theme.textTheme.bodyLarge)),
                        const SizedBox(width: 8),
                        Text('$uses', style: theme.textTheme.titleMedium),
                      ],
                    ),
                    const SizedBox(height: 4),
                    ExcludeSemantics(
                      child: LinearProgressIndicator(
                        value: max(.02, uses / most),
                        minHeight: 8,
                        borderRadius: BorderRadius.circular(8),
                        color: quiet ? theme.colorScheme.outline.withValues(alpha: .5) : theme.colorScheme.tertiary,
                        backgroundColor: theme.colorScheme.surfaceContainerLow,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Ai extends StatelessWidget {
  const _Ai(this.ai);

  final Map<String, dynamic> ai;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final answers = _UsageScreenState._int(ai['answers']), sent = _UsageScreenState._int(ai['sent']), received = _UsageScreenState._int(ai['received']);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('${ai['name']}', style: theme.textTheme.titleMedium),
                Text('${ai['model']}${ai['own'] == true ? ', own key' : ''}', style: theme.textTheme.bodySmall),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(answers == 1 ? '1 answer' : '$answers answers', style: theme.textTheme.titleMedium),
              Text(sent + received > 0 ? '${shortNumber(sent)} tokens in, ${shortNumber(received)} out' : 'Tokens not told', style: theme.textTheme.bodySmall),
            ],
          ),
        ],
      ),
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 30, bottom: 6),
        child: Text(text, style: Theme.of(context).textTheme.titleLarge),
      );
}
