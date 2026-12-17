import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../state/app_state.dart';
import '../theme.dart';
import 'common.dart';

/// One AI in Settings → Smart import: its switch, its key (or Ollama's address), a Test button that turns it on
/// when the key works, and the model to use. [onSettings] gets the server's new settings after every change.
/// It sits in a reorderable list: its handle drags it to another place in the order.
class AiProviderCard extends StatefulWidget {
  const AiProviderCard({
    super.key,
    required this.provider,
    required this.position,
    required this.firstOn,
    required this.onSettings,
  });

  final AiProvider provider;

  /// Its place in the order, from 1. Its index in the reorderable list is one less.
  final int position;

  /// It is the first AI that is on, so it is the one asked.
  final bool firstOn;
  final ValueChanged<Map> onSettings;

  @override
  State<AiProviderCard> createState() => _AiProviderCardState();
}

class _AiProviderCardState extends State<AiProviderCard> {
  final _field = TextEditingController();
  bool _busy = false;
  bool _changingKey = false;
  bool _connected = false;
  String? _problem;

  AiProvider get _p => widget.provider;

  @override
  void initState() {
    super.initState();
    if (_p.isOllama) _field.text = _p.url;
  }

  @override
  void didUpdateWidget(AiProviderCard old) {
    super.didUpdateWidget(old);
    if (_p.isOllama && old.provider.url != _p.url && !_busy) _field.text = _p.url;
  }

  @override
  void dispose() {
    _field.dispose();
    super.dispose();
  }

  Future<void> _run(Future<Object?> Function() call, {bool test = false}) async {
    setState(() {
      _busy = true;
      _problem = null;
      if (test) _connected = false;
    });
    try {
      final data = await call() as Map;
      if (!mounted) return;
      setState(() {
        if (test) {
          _connected = true;
          _changingKey = false;
          if (!_p.isOllama) _field.clear();
        }
      });
      widget.onSettings(data);
    } catch (e) {
      if (mounted) setState(() => _problem = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _test() {
    final api = AppScope.read(context).api;
    final value = _field.text.trim();
    final body = _p.isOllama ? {'url': value} : {if (value.isNotEmpty) 'key': value};
    _run(() => api.post('/api/settings/ai/${_p.kind}/test', body), test: true);
  }

  void _switch(bool on) {
    final api = AppScope.read(context).api;
    _run(() => api.put('/api/settings/ai/${_p.kind}', {'enabled': on}));
  }

  void _remove() {
    final api = AppScope.read(context).api;
    setState(() => _connected = false);
    _run(() => api.delete('/api/settings/ai/${_p.kind}'));
  }

  Future<void> _chooseModel() async {
    final picked = await openSheet<String>(context, (sheet) {
      return SafeArea(
        child: ConstrainedBox(
          constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheet).height * 0.7),
          child: ListView(
            shrinkWrap: true,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Text('${_p.name} model', style: Theme.of(sheet).textTheme.headlineSmall),
              ),
              for (final model in _p.models)
                SheetOption(
                  icon: model == _p.model ? Icons.radio_button_checked : Icons.radio_button_unchecked,
                  label: model,
                  onTap: () => Navigator.pop(sheet, model),
                ),
              const SizedBox(height: 12),
            ],
          ),
        ),
      );
    });
    if (picked == null || picked == _p.model || !mounted) return;
    final api = AppScope.read(context).api;
    _run(() => api.put('/api/settings/ai/${_p.kind}', {'model': picked}));
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final dark = theme.brightness == Brightness.dark;
    final good = dark ? const Color(0xFF8FD18F) : const Color(0xFF2E7D32);
    final on = _p.enabled && _p.ready;
    final String status;
    if (on) {
      status = widget.firstOn ? 'On · asked first' : 'On · asked if the ones above fail';
    } else if (_p.ready) {
      status = 'Off';
    } else {
      status = 'Not set up';
    }
    final showField = _p.isOllama || !_p.hasKey || _changingKey;
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.fromLTRB(16, 12, 8, 16),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: on ? good.withValues(alpha: 0.55) : scheme.outlineVariant, width: on ? 2 : 1),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 36,
                height: 36,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: on ? good.withValues(alpha: 0.16) : scheme.surfaceContainerLow,
                  shape: BoxShape.circle,
                ),
                child: Text(
                  '${widget.position}',
                  style: TextStyle(fontFamily: titleFont, fontWeight: FontWeight.w800, fontSize: 16, color: on ? good : scheme.onSurfaceVariant),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(_p.name, style: theme.textTheme.titleMedium),
                    Text(status, style: theme.textTheme.bodySmall?.copyWith(color: on ? good : null)),
                  ],
                ),
              ),
              ReorderableDragStartListener(
                key: ValueKey('drag-${_p.kind}'),
                index: widget.position - 1,
                enabled: !_busy,
                child: Tooltip(
                  message: 'Drag to change the order',
                  child: SizedBox(
                    width: 44,
                    height: 44,
                    child: Icon(Icons.drag_indicator_rounded, color: scheme.onSurfaceVariant),
                  ),
                ),
              ),
              Switch(
                value: _p.enabled && _p.ready,
                activeThumbColor: Palette.saffron,
                onChanged: _busy || !_p.ready ? null : _switch,
              ),
            ],
          ),
          Padding(
            padding: const EdgeInsets.only(right: 8, top: 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(_p.note, style: theme.textTheme.bodySmall),
                const SizedBox(height: 12),
                if (showField)
                  TextField(
                    controller: _field,
                    keyboardType: _p.isOllama ? TextInputType.url : TextInputType.visiblePassword,
                    obscureText: !_p.isOllama,
                    autocorrect: false,
                    enableSuggestions: false,
                    decoration: fieldDecoration(
                      context,
                      label: _p.isOllama ? 'Ollama address' : 'API key',
                      hint: _p.isOllama ? 'http://192.168.1.20:11434' : 'Paste your ${_p.name} key',
                    ),
                  )
                else
                  Row(
                    children: [
                      Icon(Icons.key_rounded, size: 18, color: scheme.onSurfaceVariant),
                      const SizedBox(width: 8),
                      Expanded(child: Text('Key saved ${_p.keyHint}', style: theme.textTheme.bodyMedium)),
                      TextButton(onPressed: _busy ? null : () => setState(() => _changingKey = true), child: const Text('Change')),
                      TextButton(onPressed: _busy ? null : _remove, child: const Text('Remove')),
                    ],
                  ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    FilledButton.tonalIcon(
                      onPressed: _busy ? null : _test,
                      icon: _busy
                          ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                          : const Icon(Icons.wifi_tethering_rounded),
                      label: Text(_busy ? 'Testing…' : 'Test'),
                    ),
                    const SizedBox(width: 12),
                    if (_connected && _problem == null)
                      Expanded(
                        child: Row(
                          children: [
                            Icon(Icons.check_circle_rounded, color: good, size: 20),
                            const SizedBox(width: 6),
                            Flexible(child: Text('Connected, saved and on', style: theme.textTheme.bodyMedium?.copyWith(color: good, fontWeight: FontWeight.w700))),
                          ],
                        ),
                      ),
                  ],
                ),
                if (_problem != null) ...[
                  const SizedBox(height: 8),
                  Text(_problem!, style: theme.textTheme.bodySmall?.copyWith(color: scheme.error)),
                ],
                if (_p.ready && _p.models.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  InkWell(
                    onTap: _busy ? null : _chooseModel,
                    borderRadius: BorderRadius.circular(14),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 8),
                      child: Row(
                        children: [
                          Text('Model', style: theme.textTheme.bodySmall),
                          const SizedBox(width: 10),
                          Expanded(child: Text(_p.model, style: theme.textTheme.titleSmall, overflow: TextOverflow.ellipsis)),
                          Icon(Icons.expand_more_rounded, color: scheme.onSurfaceVariant),
                        ],
                      ),
                    ),
                  ),
                ],
                if (_p.isOllama && _p.ready) ...[
                  Align(
                    alignment: Alignment.centerLeft,
                    child: TextButton(onPressed: _busy ? null : _remove, child: const Text('Remove Ollama')),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}
