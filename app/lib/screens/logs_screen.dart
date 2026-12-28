import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../util/app_log.dart';
import '../util/foreground.dart';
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

  List<LogLine> get _shown {
    final lines = _serverTab ? _server : AppLog.lines;
    return lines.where((line) => !_problemsOnly || line.isProblem).toList().reversed.toList();
  }

  /// The log as text, newest line first like on screen: an app that cuts a long message short (seen 18 Dec: a
  /// shared log arrived cut off at 5:18 am, its newest lines lost) then drops the oldest lines, not the newest.
  String _asText() {
    final title = _serverTab ? 'Dishstash server log' : 'Dishstash $appVersion phone log';
    final about = (_serverTab ? _about : AppLog.facts.value).entries.map((fact) => '${fact.key}: ${fact.value}').join('\n');
    return '$title, newest first\n$about\n\n${_shown.map((line) => line.asText()).join('\n')}';
  }

  Future<void> _copy() async {
    await Clipboard.setData(ClipboardData(text: _asText()));
    if (mounted) showMessage(context, 'Log copied.');
  }

  Future<void> _clearPhone() async {
    await AppLog.clear();
    if (mounted) setState(() {});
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
                const SizedBox(width: 10),
                FilterChip(
                  label: const Text('Problems'),
                  selected: _problemsOnly,
                  onSelected: (value) => setState(() => _problemsOnly = value),
                ),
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
                          title: _problemsOnly ? 'No problems' : 'Nothing logged yet',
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
                          ? _LogRow(line: shown[index - 1])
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
class _About extends StatelessWidget {
  const _About({required this.facts});

  final Map<String, String> facts;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    if (facts.isEmpty) return const SizedBox.shrink();
    return Container(
      key: const ValueKey('log-about'),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: theme.colorScheme.surfaceContainerLow, borderRadius: BorderRadius.circular(14)),
      child: Column(
        children: [
          for (final fact in facts.entries)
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
    final Color color;
    switch (line.level) {
      case 'error':
      case 'critical':
        color = scheme.error;
      case 'warning':
        color = const Color(0xFFC77A00);
      default:
        color = scheme.onSurfaceVariant;
    }
    final now = DateTime.now();
    String two(int n) => n.toString().padLeft(2, '0');
    String clock(DateTime t) {
      final sameDay = t.year == now.year && t.month == now.month && t.day == now.day;
      return '${sameDay ? '' : '${t.day}/${t.month} '}${two(t.hour)}:${two(t.minute)}:${two(t.second)}';
    }

    final time = line.count > 1 ? '${clock(line.first)} – ${clock(line.time)}' : clock(line.time);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                decoration: BoxDecoration(color: color.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(6)),
                child: Text(line.level.toUpperCase(), style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w800, color: color, letterSpacing: 0.4)),
              ),
              const SizedBox(width: 8),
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
