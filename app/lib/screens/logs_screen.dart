import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/app_log.dart';
import '../util/foreground.dart';
import '../util/log_entries.dart';
import '../widgets/common.dart';
import 'guide_screen.dart';

/// Settings → Logs: what the server and this phone did, and what went wrong, newest first.
/// The server's log is for the admin; it refreshes by itself while open, so you can watch a test happen.
class LogsScreen extends StatefulWidget {
  const LogsScreen({super.key});

  @override
  State<LogsScreen> createState() => _LogsScreenState();
}

class _LogsScreenState extends State<LogsScreen> {
  bool _serverTab = true;
  bool _problemsOnly = false;
  bool _savingOnly = false;
  final _search = TextEditingController();
  final Set<String> _open = {}; // the tasks whose steps are shown
  final List<LogLine> _server = [];
  int _last = 0;
  String? _started;
  String? _serverProblem;
  Map<String, String> _about = const {};
  bool _loading = false;
  Timer? _refresh;

  bool get _admin => AppScope.read(context).user?.isAdmin == true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!_admin) {
        setState(() => _serverTab = false);
        return;
      }
      _loadServer();
      _refresh = Timer.periodic(const Duration(seconds: 4), (_) {
        if (appInForeground) _loadServer(quiet: true);
      });
    });
  }

  @override
  void dispose() {
    _refresh?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<void> _loadServer({bool quiet = false}) async {
    if (_loading) return;
    _loading = true;
    if (!quiet) setState(() {});
    try {
      final data = await AppScope.read(context).api.get('/api/logs', query: {'since': '$_last', 'limit': '2000'}) as Map;
      if (!mounted) return;
      final lines = (data['lines'] as List? ?? const [])
          .whereType<Map>()
          .map((item) => LogLine.fromJson(Map<String, dynamic>.from(item)))
          .toList();
      setState(() {
        // the server started again: its numbers begin from the start, so everything is asked for again
        final again = _last > 0 && _started != null && data['started'] != _started;
        _started = data['started'] as String?;
        if (again) {
          _server.clear();
          _last = 0;
          _serverProblem = null;
          return;
        }
        _server.addAll(lines);
        if (data['about'] is Map) _about = {for (final fact in (data['about'] as Map).entries) '${fact.key}': '${fact.value}'};
        _last = int.tryParse('${data['last']}') ?? _last;
        _serverProblem = null;
      });
    } catch (e) {
      if (mounted) setState(() => _serverProblem = e.toString());
    } finally {
      _loading = false;
      if (mounted && !quiet) setState(() {});
    }
  }

  List<LogEntry> get _shown {
    final asked = _search.text.trim();
    return [
      for (final entry in logEntries(_serverTab ? _server : AppLog.lines))
        if ((!_problemsOnly || entry.isProblem) && (!_serverTab || !_savingOnly || entry.isSaving) && (asked.isEmpty || entry.has(asked))) entry,
    ];
  }

  /// The log as text, newest line first like on screen: an app that cuts a long message short (seen 18 Dec: a
  /// shared log arrived cut off at 5:18 am, its newest lines lost) then drops the oldest lines, not the newest.
  String _asText([List<LogEntry>? only]) {
    final title = _serverTab ? 'Dishstash server log' : 'Dishstash $appVersion phone log';
    final about = (_serverTab ? _about : AppLog.facts.value).entries.map((fact) => '${fact.key}: ${fact.value}').join('\n');
    return '$title, newest first\n$about\n\n${(only ?? _shown).map((entry) => entry.asText()).join('\n')}';
  }

  /// The whole log, or [only] one thing in it to send to whoever helps.
  Future<void> _copy([LogEntry? only]) async {
    await Clipboard.setData(ClipboardData(text: _asText(only == null ? null : [only])));
    if (mounted) showMessage(context, only == null ? 'Log copied.' : 'Copied, with its steps.');
  }

  Future<void> _clearPhone() async {
    await AppLog.clear();
    if (mounted) setState(() {});
  }

  Widget _row(LogEntry entry) {
    if (!entry.isTask) return _LogRow(line: entry.head);
    final task = entry.head.task;
    return _TaskRow(
      key: ValueKey('task-$task'),
      entry: entry,
      open: _open.contains(task),
      onTap: () => setState(() => _open.contains(task) ? _open.remove(task) : _open.add(task)),
      onCopy: () => _copy(entry),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final shown = _shown;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Logs'),
        actions: [
          IconButton(tooltip: 'Copy', onPressed: shown.isEmpty ? null : _copy, icon: const Icon(Icons.copy_all_rounded)),
          IconButton(
            tooltip: 'Share',
            onPressed: shown.isEmpty ? null : () => Native.shareText(_asText(), subject: 'Dishstash log'),
            icon: const Icon(Icons.ios_share),
          ),
          const GuideButton('Logs-and-troubleshooting'),
        ],
      ),
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
            child: Row(
              children: [
                if (_admin)
                  Expanded(
                    child: SegmentedButton<bool>(
                      showSelectedIcon: false,
                      segments: const [
                        ButtonSegment(value: true, label: Text('Server')),
                        ButtonSegment(value: false, label: Text('This phone')),
                      ],
                      selected: {_serverTab},
                      onSelectionChanged: (value) => setState(() => _serverTab = value.first),
                    ),
                  )
                else
                  Expanded(child: Text('This phone', style: theme.textTheme.titleMedium)),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
            child: TextField(
              key: const ValueKey('log-search'),
              controller: _search,
              onChanged: (_) => setState(() {}),
              textInputAction: TextInputAction.search,
              decoration: fieldDecoration(
                context,
                hint: 'Search the log',
                prefix: const Icon(Icons.search_rounded),
                suffix: _search.text.isEmpty
                    ? null
                    : IconButton(tooltip: 'Clear the search', onPressed: () => setState(_search.clear), icon: const Icon(Icons.close_rounded)),
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
            child: Wrap(
              spacing: 8,
              children: [
                FilterChip(label: const Text('Problems'), selected: _problemsOnly, onSelected: (value) => setState(() => _problemsOnly = value)),
                if (_serverTab)
                  FilterChip(label: const Text('Saved recipes'), selected: _savingOnly, onSelected: (value) => setState(() => _savingOnly = value)),
              ],
            ),
          ),
          if (_serverTab && _serverProblem != null)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: Text("Couldn't read the server's log: $_serverProblem", style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.error)),
            ),
          Expanded(
            child: RefreshIndicator(
              onRefresh: () async {
                if (_serverTab) {
                  await _loadServer();
                } else {
                  setState(() {});
                }
              },
              // "nothing logged" is only true once the server has answered
              child: shown.isEmpty && _serverTab && _server.isEmpty && (_loading || _serverProblem != null)
                  ? ListView(
                      children: [
                        const SizedBox(height: 120),
                        if (_loading)
                          const Center(child: CircularProgressIndicator())
                        else
                          const EmptyState(
                            icon: Icons.cloud_off_outlined,
                            title: "Can't reach the server",
                            message: 'Its log shows up here when the connection is back. Pull down to try again.',
                          ),
                      ],
                    )
                  : shown.isEmpty
                  ? ListView(
                      children: [
                        const SizedBox(height: 120),
                        EmptyState(
                          icon: Icons.receipt_long_outlined,
                          title: _search.text.trim().isNotEmpty ? 'Nothing found' : _problemsOnly ? 'No problems' : 'Nothing logged yet',
                          message: _serverTab
                              ? 'What people do, imports step by step, AI answers, sign-ins and failed requests show up here.'
                              : 'What you do in the app, what hands-free hears, timers, the network and anything that went wrong show up here.',
                        ),
                      ],
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(16, 0, 16, 32),
                      itemCount: shown.length + 1,
                      separatorBuilder: (context, index) => index == 0 ? const SizedBox(height: 4) : const Divider(height: 1),
                      itemBuilder: (context, index) => index > 0
                          ? _row(shown[index - 1])
                          : ValueListenableBuilder<Map<String, String>>(
                              valueListenable: AppLog.facts,
                              builder: (context, facts, _) => _About(facts: _serverTab ? _about : facts),
                            ),
                    ),
            ),
          ),
          if (!_serverTab && AppLog.lines.isNotEmpty)
            SafeArea(
              top: false,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                child: TextButton(onPressed: _clearPhone, child: const Text("Clear this phone's log")),
              ),
            ),
        ],
      ),
    );
  }
}

/// What the log is from: versions, phone, network, AIs, disk. It goes along when the log is copied or shared.
/// One line until it's tapped, so the log itself is what you see first.
class _About extends StatefulWidget {
  const _About({required this.facts});

  final Map<String, String> facts;

  @override
  State<_About> createState() => _AboutState();
}

class _AboutState extends State<_About> {
  bool _open = false;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final facts = widget.facts;
    if (facts.isEmpty) return const SizedBox.shrink();
    return Material(
      key: const ValueKey('log-about'),
      color: theme.colorScheme.surfaceContainerLow,
      borderRadius: BorderRadius.circular(14),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => setState(() => _open = !_open),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          child: Column(
        children: [
          Row(
            children: [
              Expanded(child: Text(facts.values.first, style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w800))),
              Icon(_open ? Icons.expand_less_rounded : Icons.expand_more_rounded, size: 20, color: theme.colorScheme.onSurfaceVariant),
            ],
          ),
          if (_open) for (final fact in facts.entries.skip(1))
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 2),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(width: 74, child: Text(fact.key, style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w800))),
                  Expanded(child: Text(fact.value, style: theme.textTheme.bodySmall)),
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

const _amber = Color(0xFFC77A00);

String _clock(DateTime t) {
  final now = DateTime.now();
  String two(int n) => n.toString().padLeft(2, '0');
  final sameDay = t.year == now.year && t.month == now.month && t.day == now.day;
  return '${sameDay ? '' : '${t.day}/${t.month} '}${two(t.hour)}:${two(t.minute)}:${two(t.second)}';
}

class _Badge extends StatelessWidget {
  const _Badge(this.words, this.color);

  final String words;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
        decoration: BoxDecoration(color: color.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(6)),
        child: Text(words, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: color)),
      );
}

/// Saving or translating a recipe and the like: how it went, and a tap away everything that happened on the way.
class _TaskRow extends StatelessWidget {
  const _TaskRow({super.key, required this.entry, required this.open, required this.onTap, required this.onCopy});

  final LogEntry entry;
  final bool open;
  final VoidCallback onTap;
  final VoidCallback onCopy;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final good = theme.brightness == Brightness.dark ? const Color(0xFFA9C76B) : const Color(0xFF3F6B1F);
    final (words, color) = switch (entry.result) {
      'saved' => ('Saved', good),
      'done' => ('Done', good),
      'check' => ('Check it', _amber),
      'cancelled' => ('Cancelled', scheme.onSurfaceVariant),
      'already' => ('Already saved', scheme.onSurfaceVariant),
      'failed' => (entry.isSaving ? 'Not saved' : 'Failed', scheme.error),
      _ => (entry.isSaving ? 'Saving…' : 'Working…', scheme.onSurfaceVariant),
    };
    final small = theme.textTheme.bodySmall?.copyWith(fontSize: 12, height: 1.4, color: scheme.onSurfaceVariant);
    final steps = entry.steps;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          InkWell(
            onTap: onTap,
            borderRadius: BorderRadius.circular(8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    _Badge(words, color),
                    const SizedBox(width: 8),
                    Expanded(child: Text(_clock(entry.head.time), style: theme.textTheme.bodySmall)),
                    Text(steps.length == 1 ? '1 step' : '${steps.length} steps', style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w700)),
                    Icon(open ? Icons.expand_less_rounded : Icons.expand_more_rounded, size: 20, color: scheme.onSurfaceVariant),
                  ],
                ),
                const SizedBox(height: 4),
                Text(entry.head.title, style: theme.textTheme.bodyMedium?.copyWith(fontSize: 14.5, height: 1.4, fontWeight: FontWeight.w700)),
                if (entry.head.details.isNotEmpty) Text(entry.head.details, style: small),
              ],
            ),
          ),
          if (open) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.fromLTRB(12, 4, 12, 4),
              decoration: BoxDecoration(color: scheme.surfaceContainerLow, borderRadius: BorderRadius.circular(14)),
              child: Column(
                children: [
                  for (final step in steps)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 6),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          SizedBox(width: 62, child: Text(entry.after(step), style: small?.copyWith(fontWeight: FontWeight.w700))),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                SelectableText(
                                  step.title,
                                  style: theme.textTheme.bodySmall?.copyWith(
                                    fontSize: 13,
                                    height: 1.4,
                                    fontWeight: step.isProblem ? FontWeight.w700 : null,
                                    color: step.isProblem ? _amber : scheme.onSurface,
                                  ),
                                ),
                                if (step.details.isNotEmpty) SelectableText(step.details, style: small),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
            TextButton.icon(onPressed: onCopy, icon: const Icon(Icons.copy_rounded, size: 18), label: const Text('Copy this one')),
          ],
        ],
      ),
    );
  }
}

class _LogRow extends StatelessWidget {
  const _LogRow({required this.line});

  final LogLine line;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final color = switch (line.level) {
      'error' || 'critical' => scheme.error,
      'warning' => _amber,
      _ => scheme.onSurfaceVariant,
    };
    final time = line.count > 1 ? '${_clock(line.first)} – ${_clock(line.time)}' : _clock(line.time);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              if (line.isProblem) ...[
                _Badge(line.level == 'warning' ? 'Problem' : 'Error', color),
                const SizedBox(width: 8),
              ],
              Text(time, style: theme.textTheme.bodySmall),
              if (line.count > 1) ...[
                const SizedBox(width: 6),
                Text('×${line.count}', style: theme.textTheme.bodySmall?.copyWith(color: color, fontWeight: FontWeight.w800)),
              ],
              if (line.source.isNotEmpty) ...[
                const SizedBox(width: 8),
                Flexible(child: Text(line.source, style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.w700), overflow: TextOverflow.ellipsis)),
              ],
            ],
          ),
          const SizedBox(height: 4),
          SelectableText(line.title, style: theme.textTheme.bodyMedium?.copyWith(fontSize: 13.5, height: 1.4)),
          if (line.details.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: SelectableText(
                line.details,
                style: theme.textTheme.bodySmall?.copyWith(fontSize: 12, height: 1.4, color: scheme.onSurfaceVariant),
              ),
            ),
        ],
      ),
    );
  }
}
