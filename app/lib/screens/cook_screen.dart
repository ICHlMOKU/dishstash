import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/app_log.dart';
import '../util/format.dart';
import '../util/step_amounts.dart';
import '../util/step_times.dart';
import '../util/step_voice.dart';
import '../util/units.dart';
import '../util/voice_commands.dart';
import '../widgets/common.dart';
import '../widgets/timer_sheet.dart';
import '../widgets/timers_bar.dart';
import '../widgets/translate_sheet.dart';

/// Cooking mode: one step at a time in large type, the screen stays on, ingredients a tap away. The times in a step
/// start a timer with a tap, and hands-free reads the steps aloud and turns the page when you say "next".
/// Comes back with true when the last step was finished.
class CookScreen extends StatefulWidget {
  const CookScreen({super.key, required this.recipe, required this.factor, this.language = 'en'});

  final Recipe recipe;
  final double factor;

  /// The language the recipe is in, for the voice: "en", "fa"…
  final String language;

  @override
  State<CookScreen> createState() => _CookScreenState();
}

class _CookScreenState extends State<CookScreen> {
  final _pages = PageController();
  final Set<int> _done = {};
  int _page = 0;

  /// Hands-free is on: steps are read aloud, and the phone listens in between.
  bool _handsFree = false;
  bool _listening = false;
  bool _toldNoVoice = false;

  /// The server's AI voice, and whether it's the one talking now.
  StepVoice? _voice;
  bool _aiVoice = false;

  /// Goes up with everything new that is said or shown, so an answer to an older one is ignored.
  int _turn = 0;
  StreamSubscription<String>? _heard;
  StreamSubscription<String>? _stopped;

  // the first page lists the ingredients, then one page per step
  int get _pageCount => widget.recipe.steps.length + 1;

  @override
  void initState() {
    super.initState();
    Native.keepScreenOn(true);
  }

  @override
  void dispose() {
    _heard?.cancel();
    _stopped?.cancel();
    if (_handsFree) unawaited(Native.hush());
    Native.keepScreenOn(false);
    _pages.dispose();
    super.dispose();
  }

  void _go(int page) {
    _pages.animateToPage(page, duration: const Duration(milliseconds: 280), curve: Curves.easeOutCubic);
  }

  String _stepText(int page) =>
      showStep(widget.recipe.steps[page - 1].text, factor: widget.factor, units: AppScope.read(context).units);

  // timers -----------------------------------------------------------------------------------------------------------

  String get _timerLabel => _page == 0 ? widget.recipe.title : 'Step $_page · ${widget.recipe.title}';

  // hands-free -------------------------------------------------------------------------------------------------------

  bool get _persian => widget.language == 'fa';

  Future<void> _toggleHandsFree() async {
    if (_handsFree) {
      _stopHandsFree();
      return;
    }
    if (!await Native.mayListen()) {
      if (mounted) showMessage(context, "Dishstash can't use the microphone. Allow it for Dishstash in your phone's settings.");
      return;
    }
    if (!mounted) return;
    _heard ??= Native.heard.listen(_onHeard);
    _stopped ??= Native.voiceStopped.listen(_onVoiceStopped);
    AppLog.info('Hands-free cooking on (${widget.language})');
    setState(() => _handsFree = true);
    await _sayPage();
  }

  void _stopHandsFree() {
    _turn++;
    unawaited(Native.hush());
    if (mounted && _handsFree) {
      setState(() {
        _handsFree = false;
        _listening = false;
      });
    }
  }

  void _onVoiceStopped(String why) {
    AppLog.warning('Hands-free: listening stopped ($why)');
    if (!mounted || !_handsFree) return;
    _stopHandsFree();
    final language = recipeLanguages[widget.language] ?? widget.language;
    showMessage(context, why == 'language'
        ? "Your phone can't listen in $language yet. Download it in the phone's speech settings, or translate the recipe."
        : 'Your phone stopped listening. Tap the microphone to try again.');
  }

  void _onHeard(String said) {
    final command = _handsFree && _listening ? commandIn(said) : null;
    if (command == null) return;
    AppLog.info('Hands-free: heard "$said"');
    // the phone repeats what it heard as it goes on listening: one command turns one page
    if (command != VoiceCommand.back || _page > 0) _listening = false;
    switch (command) {
      case VoiceCommand.next:
        if (_page < _pageCount - 1) {
          _go(_page + 1);
        } else {
          _stopHandsFree();
          Navigator.of(context).pop(true);
        }
      case VoiceCommand.back:
        if (_page > 0) _go(_page - 1);
      case VoiceCommand.repeat:
        unawaited(_sayPage());
      case VoiceCommand.ingredients:
        unawaited(_say(_ingredientsAloud()));
      case VoiceCommand.timer:
        final times = _page == 0 ? const <StepTime>[] : timesIn(widget.recipe.steps[_page - 1].text);
        if (times.isEmpty) {
          unawaited(_say(_persian ? 'این مرحله زمان ندارد.' : 'This step has no time in it.'));
        } else {
          unawaited(startTimer(context, _timerLabel, times.first.duration));
          unawaited(_say(_persian ? 'تایمر روشن شد.' : 'Timer started.'));
        }
      case VoiceCommand.stop:
        _stopHandsFree();
    }
  }

  String _ingredientsAloud() {
    final units = AppScope.read(context).units;
    final weights = _weights;
    return widget.recipe.ingredients
        .map((i) => showIngredient(i.text, factor: widget.factor, units: units, grams: weights[i.text]))
        .join('.\n');
  }

  Future<void> _sayPage() => _say(_pageAloud(_page));

  String _pageAloud(int page) {
    if (page > 0) return _stepText(page);
    return _persian
        ? '${widget.recipe.title}. مواد را آماده کنید و بعد بگویید: بعدی.'
        : widget.language == 'en'
            ? '${widget.recipe.title}. Get your ingredients ready, then say: next.'
            : widget.recipe.title;
  }

  /// Reads [text] aloud, then listens.
  Future<void> _say(String text) async {
    final turn = ++_turn;
    setState(() => _listening = false);
    final state = AppScope.read(context);
    final voice = state.aiEnabled ? _voice ??= StepVoice(state.api, widget.recipe.id, widget.language) : null;
    // a new recipe's first step takes a few seconds; after that the next one is fetched while this one is read
    final sound = await voice?.fetch(text).timeout(const Duration(seconds: 15), onTimeout: () => null);
    if (!mounted || !_handsFree || turn != _turn) return;
    if (voice != null && _page < _pageCount - 1) unawaited(voice.fetch(_pageAloud(_page + 1)));
    setState(() => _aiVoice = sound != null);
    var how = sound == null ? 'error' : await Native.play(sound);
    if (!mounted || !_handsFree || turn != _turn) return;
    if (how == 'error') how = await Native.speak(text, widget.language);
    if (!mounted || !_handsFree || turn != _turn) return;
    if (how == 'no-voice' && !_toldNoVoice) {
      _toldNoVoice = true;
      final language = recipeLanguages[widget.language] ?? widget.language;
      showMessage(context, 'Your phone has no $language voice, so it only listens. Translate the recipe to English to have it read aloud.');
    }
    setState(() => _listening = true);
    await Native.listen(widget.language);
  }

  void _showIngredients() {
    openSheet<void>(context, (sheet) => StatefulBuilder(
          builder: (sheet, setSheet) => SafeArea(
            child: ConstrainedBox(
              constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheet).height * 0.8),
              child: ListView(
                shrinkWrap: true,
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
                children: [
                  Text('Ingredients', style: Theme.of(sheet).textTheme.headlineSmall),
                  const SizedBox(height: 8),
                  ..._ingredientTiles(sheet, () => setSheet(() {})),
                ],
              ),
            ),
          ),
        ));
  }

  /// What each ingredient line weighs, when the nutrition estimate worked it out.
  Map<String, double> get _weights => {
        for (final item in widget.recipe.nutritionEstimate?.items ?? const <NutritionItem>[]) item.text: item.grams,
      };

  List<Widget> _ingredientTiles(BuildContext context, VoidCallback refresh) {
    final theme = Theme.of(context);
    final units = AppScope.of(context).units;
    final tiles = <Widget>[];
    String? group;
    final items = widget.recipe.ingredients;
    for (var i = 0; i < items.length; i++) {
      if (items[i].group != group) {
        group = items[i].group;
        if (group != null && group.isNotEmpty) {
          tiles.add(Padding(
            padding: const EdgeInsets.only(top: 14, bottom: 2),
            child: Text(group, style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.onSurfaceVariant)),
          ));
        }
      }
      final done = _done.contains(i);
      tiles.add(InkWell(
        onTap: () {
          setState(() => done ? _done.remove(i) : _done.add(i));
          refresh();
        },
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 10),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(done ? Icons.check_circle : Icons.radio_button_unchecked, color: done ? Palette.pistachio : theme.colorScheme.outline),
              const SizedBox(width: 14),
              Expanded(
                child: Text(
                  showIngredient(
                    items[i].text,
                    factor: widget.factor,
                    units: units,
                    grams: _weights[items[i].text],
                  ),
                  style: theme.textTheme.bodyLarge?.copyWith(
                    fontSize: 19,
                    decoration: done ? TextDecoration.lineThrough : null,
                    color: done ? theme.colorScheme.onSurfaceVariant : null,
                  ),
                ),
              ),
            ],
          ),
        ),
      ));
    }
    return tiles;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final units = AppScope.of(context).units;
    final steps = widget.recipe.steps;
    final last = _page == _pageCount - 1;
    final times = _page == 0 ? const <StepTime>[] : timesIn(steps[_page - 1].text);
    return Scaffold(
      appBar: AppBar(
        backgroundColor: theme.colorScheme.surface,
        title: Text(
          _page == 0 ? 'Get ready' : 'Step $_page of ${steps.length}',
          style: theme.textTheme.titleMedium,
        ),
        actions: [
          IconButton(
            key: const ValueKey('hands-free'),
            tooltip: _handsFree ? 'Turn off hands-free' : 'Hands-free: read aloud and listen',
            isSelected: _handsFree,
            icon: Icon(_handsFree ? Icons.mic_rounded : Icons.mic_none_rounded, color: _handsFree ? Palette.saffron : null),
            onPressed: _toggleHandsFree,
          ),
          if (widget.recipe.ingredients.isNotEmpty)
            TextButton.icon(onPressed: _showIngredients, icon: const Icon(Icons.list_alt), label: const Text('Ingredients')),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            LinearProgressIndicator(
              value: (_page + 1) / _pageCount,
              backgroundColor: theme.colorScheme.surfaceContainerLow,
              color: Palette.saffron,
              minHeight: 4,
            ),
            Expanded(
              child: PageView.builder(
                controller: _pages,
                itemCount: _pageCount,
                onPageChanged: (page) {
                  setState(() => _page = page);
                  if (_handsFree) unawaited(_sayPage());
                },
                itemBuilder: (context, index) {
                  if (index == 0) {
                    return ListView(
                      padding: const EdgeInsets.fromLTRB(24, 24, 24, 24),
                      children: [
                        Text(widget.recipe.title, style: theme.textTheme.headlineMedium),
                        const SizedBox(height: 8),
                        Text('Gather these first. Tap each one as you get it out.', style: theme.textTheme.bodyMedium),
                        const SizedBox(height: 12),
                        ..._ingredientTiles(context, () {}),
                      ],
                    );
                  }
                  return SingleChildScrollView(
                    padding: const EdgeInsets.fromLTRB(28, 36, 28, 28),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('$index', style: const TextStyle(fontFamily: titleFont, fontWeight: FontWeight.w800, fontSize: 64, height: 1, color: Palette.saffron)),
                        const SizedBox(height: 20),
                        SizedBox(
                          width: double.infinity,
                          child: Text(
                            showStep(steps[index - 1].text, factor: widget.factor, units: units),
                            textDirection: directionOf(steps[index - 1].text),
                            style: theme.textTheme.bodyLarge?.copyWith(fontSize: 26, height: 1.45),
                          ),
                        ),
                      ],
                    ),
                  );
                },
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 4, 20, 4),
              child: Wrap(
                alignment: WrapAlignment.center,
                spacing: 10,
                runSpacing: 8,
                children: [
                  for (final time in times)
                    ActionChip(
                      avatar: const Icon(Icons.timer_outlined, size: 20),
                      label: Text('Start ${shortTime(time.duration)}'),
                      onPressed: () => startTimer(context, _timerLabel, time.duration),
                    ),
                  // always there: many recipes never say how long
                  ActionChip(
                    key: const ValueKey('set-timer'),
                    avatar: Icon(times.isEmpty ? Icons.timer_outlined : Icons.more_time_rounded, size: 20),
                    label: Text(times.isEmpty ? 'Set a timer' : 'Other time'),
                    onPressed: () => pickTimer(context, _timerLabel),
                  ),
                ],
              ),
            ),
            if (_handsFree)
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 4, 20, 4),
                child: Text(
                  !_listening
                      ? (_aiVoice ? 'Reading with an AI voice…' : 'Reading…')
                      : _persian
                          ? 'بگویید: بعدی، قبلی، دوباره، تایمر، مواد، بس'
                          : 'Say: next, back, repeat, timer, ingredients or stop',
                  textDirection: _persian && _listening ? TextDirection.rtl : null,
                  style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                ),
              ),
            const TimersBar(),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 16),
              child: Row(
                children: [
                  if (_page > 0)
                    Expanded(
                      child: OutlinedButton(
                        style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(56)),
                        onPressed: () => _go(_page - 1),
                        child: const Text('Back'),
                      ),
                    ),
                  if (_page > 0) const SizedBox(width: 12),
                  Expanded(
                    flex: 2,
                    child: FilledButton(
                      style: FilledButton.styleFrom(
                        minimumSize: const Size.fromHeight(56),
                        backgroundColor: Palette.saffron,
                        foregroundColor: Palette.onSaffron,
                        textStyle: theme.textTheme.labelLarge?.copyWith(fontSize: 17, fontWeight: FontWeight.w700),
                      ),
                      onPressed: last ? () => Navigator.of(context).pop(true) : () => _go(_page + 1),
                      child: Text(last ? 'Done' : (_page == 0 ? 'Start' : 'Next step')),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
