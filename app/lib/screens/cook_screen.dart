import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/app_log.dart';
import '../util/cook_timers.dart';
import '../util/format.dart';
import '../util/questions.dart';
import '../util/step_amounts.dart';
import '../util/step_times.dart';
import '../util/step_voice.dart';
import '../util/wrist.dart';
import '../util/units.dart';
import '../util/voice_commands.dart';
import '../widgets/ask_sheet.dart';
import '../widgets/common.dart';
import '../widgets/see_it.dart';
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

  /// Hands-free is on: steps are read aloud, and the phone listens all the while.
  bool _handsFree = false;
  bool _toldNoVoice = false;

  /// The server's AI voice, and whether a step is still on its way.
  StepVoice? _voice;
  bool _fetching = false;

  final _ear = VoiceEar();

  /// What is being read aloud, or was last: the phone hears that too, and it isn't someone talking.
  String _reading = '';
  bool _speaking = false;
  DateTime _quietSince = DateTime(2000);

  /// "Timer" was said without a time, so the next number is the answer to "How many minutes?".
  bool _askingTime = false;
  int _notUnderstood = 0;

  /// "Ask" was said on its own, so what comes next, until then, is the question.
  DateTime _wonderingUntil = DateTime(2000);
  bool _thinking = false;
  Questions? _questions;
  Timer? _stopAsking;

  final _cooking = Stopwatch()..start();

  /// Goes up with everything new that is said or shown, so an answer to an older one is ignored.
  int _turn = 0;
  StreamSubscription<Heard>? _heard;
  StreamSubscription<String>? _notes;
  StreamSubscription<String>? _stopped;
  StreamSubscription<String>? _buttons;
  DateTime? _rings; // when the timer on the wrist ends
  int _shown = -1; // the page that's on the wrist

  // the first page lists the ingredients, then one page per step
  int get _pageCount => widget.recipe.steps.length + 1;

  @override
  void initState() {
    super.initState();
    Native.keepScreenOn(true);
    _buttons = Native.stepButtons.listen(_onButton);
    CookTimers.instance.addListener(_timersChanged);
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      await Wrist.start();
      if (mounted) await _toWrist();
    });
    AppLog.info(
      'Started cooking "${widget.recipe.title}"',
      details: '${widget.recipe.steps.length} steps · ${widget.recipe.ingredients.length} ingredients · amounts ×${widget.factor.toStringAsFixed(2)} · '
          'language ${widget.language}',
    );
  }

  @override
  void dispose() {
    AppLog.info('Left cooking mode', details: '$_where · open for ${shortTime(Duration(seconds: _cooking.elapsed.inSeconds + 1))}');
    _stopAsking?.cancel();
    _buttons?.cancel();
    CookTimers.instance.removeListener(_timersChanged);
    unawaited(Native.cookDone());
    _heard?.cancel();
    _notes?.cancel();
    _stopped?.cancel();
    if (_handsFree) unawaited(Native.hush());
    Native.keepScreenOn(false);
    _questions?.dispose();
    _pages.dispose();
    super.dispose();
  }

  // on the watch -----------------------------------------------------------------------------------------------------

  /// The page that's open as a message with buttons: Android shows it on a watch too.
  Future<void> _toWrist() async {
    _rings = CookTimers.instance.timers.where((t) => !t.done).firstOrNull?.endsAt;
    if (!await Wrist.ready() || !mounted) return;
    final times = _page == 0 ? const <StepTime>[] : timesIn(_stepText(_page));
    final shown = _shown;
    _shown = _page;
    await Native.cookStep(
      title: _page == 0 ? widget.recipe.title : 'Step $_page of ${widget.recipe.steps.length}',
      text: _page == 0 ? 'Get your ingredients ready.' : _stepText(_page),
      next: _page == 0 ? 'Start' : (_page == _pageCount - 1 ? 'Done' : 'Next'),
      timer: times.isEmpty ? '' : 'Start ${shortTime(times.first.duration)}',
      ends: _rings,
      buzz: shown != _shown,
    );
  }

  void _timersChanged() {
    if (CookTimers.instance.timers.where((t) => !t.done).firstOrNull?.endsAt != _rings) unawaited(_toWrist());
  }

  void _onButton(String what) {
    if (!mounted || !(ModalRoute.of(context)?.isActive ?? false)) return;
    AppLog.info('Cooking: "$what" was tapped on the watch or in the message', details: _where);
    if (what == 'timer') {
      final times = _page == 0 ? const <StepTime>[] : timesIn(_stepText(_page));
      if (times.isNotEmpty) unawaited(startTimer(context, _timerLabel, times.first.duration));
    } else if (_page < _pageCount - 1) {
      // behind another app nothing is drawn, so nothing would glide there either
      if (WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed) {
        _go(_page + 1);
      } else {
        _pages.jumpToPage(_page + 1);
      }
    } else if (ModalRoute.of(context)?.isCurrent ?? false) {
      Navigator.of(context).pop(true);
    }
  }

  void _go(int page) {
    _pages.animateToPage(page, duration: const Duration(milliseconds: 280), curve: Curves.easeOutCubic);
  }

  String _stepText(int page) =>
      showStep(widget.recipe.steps[page - 1].text, factor: widget.factor, units: AppScope.read(context).units);

  // questions --------------------------------------------------------------------------------------------------------

  Questions get _asking => _questions ??= Questions(AppScope.read(context).api, widget.recipe.id, () {
        final units = AppScope.read(context).units;
        final servings = widget.recipe.servings;
        return {
          'step': _page == 0 ? null : _page - 1,
          'servings': servings == null ? '' : '${(servings * widget.factor).round()} servings',
          'steps': [for (final step in widget.recipe.steps) showStep(step.text, factor: widget.factor, units: units)],
          'ingredients': [
            for (final line in widget.recipe.ingredients) showIngredient(line.text, factor: widget.factor, units: units, grams: _weights[line.text]),
          ],
        };
      });

  /// Asked aloud, so answered aloud.
  Future<void> _answer(String question) async {
    if (!AppScope.read(context).aiEnabled) {
      return _say(_persian ? 'برای پاسخ به سوال، اول یک هوش مصنوعی را در تنظیمات روشن کنید.' : 'Turn on an AI in the settings first, then I can answer questions.');
    }
    final turn = ++_turn;
    setState(() => _thinking = true);
    final answer = await _asking.ask(question);
    if (!mounted) return;
    setState(() => _thinking = false);
    if (_handsFree && turn == _turn) await _say(answer);
  }

  /// Starts answering when what was heard is a question. Only once the person is done talking.
  bool _takeQuestion(Heard heard, String reading) {
    if (!heard.finished || heard.texts.isEmpty) return false;
    final text = heard.texts.first;
    final waited = _wonderingUntil.isAfter(DateTime.now());
    final question = questionIn(text, reading: reading) ?? (waited ? followUp(text, reading: reading) : null);
    if (question == null) return false;
    _ear.answered(heard);
    _tookIn(heard, text, 'a question');
    _interrupt();
    unawaited(_answer(question));
    return true;
  }

  // timers -----------------------------------------------------------------------------------------------------------

  String get _where => _page == 0 ? 'ingredients page' : 'step $_page of ${widget.recipe.steps.length}';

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
    _notes ??= Native.voiceNotes.listen((note) => AppLog.info('Hands-free: $note'));
    _stopped ??= Native.voiceStopped.listen(_onVoiceStopped);
    AppLog.info('Hands-free on', details: 'language ${widget.language} · $_where · AI on the server: ${AppScope.read(context).aiEnabled ? 'yes' : 'no'}');
    setState(() => _handsFree = true);
    await _sayPage();
  }

  void _stopHandsFree() {
    _turn++;
    _askingTime = false;
    _stopAsking?.cancel();
    unawaited(Native.hush());
    if (!_handsFree) return;
    AppLog.info('Hands-free off', details: _where);
    if (mounted) {
      setState(() {
        _handsFree = false;
        _fetching = false;
        _speaking = false;
      });
    }
  }

  /// Listens on, or [fresh], so the words of the command just taken aren't heard again.
  void _listen({bool fresh = false}) => unawaited(Native.listen(widget.language, words: commandWords(widget.language), fresh: fresh));

  void _onVoiceStopped(String why) {
    AppLog.warning('Hands-free: listening stopped ($why)');
    if (!mounted || !_handsFree) return;
    _stopHandsFree();
    final language = recipeLanguages[widget.language] ?? widget.language;
    showMessage(context, why == 'language'
        ? "Your phone can't listen in $language yet. Download it in the phone's speech settings, or translate the recipe."
        : 'Your phone stopped listening. Tap the microphone to try again.');
  }

  void _onHeard(Heard heard) {
    if (!_handsFree || !mounted || _ear.isAnswered(heard)) return;
    // the last words read can reach the phone's ears a moment after they were said
    final reading = _speaking || DateTime.now().difference(_quietSince) < const Duration(milliseconds: 2500) ? _reading : '';
    if (_takeQuestion(heard, reading)) return;
    if (_takeTime(heard, (text) => timerIn(text, reading: reading))) return;
    final taken = _ear.take(heard, reading: reading);
    if (taken == null) {
      if (_askingTime && _takeTime(heard, (text) => isEcho(text, reading) ? null : spokenTime(text))) return;
      if (heard.finished) _missed(heard, reading);
      return;
    }
    final (command, text) = taken;
    _tookIn(heard, text, command.name);
    if (command == VoiceCommand.stop) return _stopHandsFree();
    _interrupt();
    switch (command) {
      case VoiceCommand.next:
        if (_page < _pageCount - 1) {
          _go(_page + 1);
        } else {
          _stopHandsFree();
          Navigator.of(context).pop(true);
        }
      case VoiceCommand.back:
        if (_page > 0) {
          _go(_page - 1);
        } else {
          unawaited(_sayPage());
        }
      case VoiceCommand.repeat:
        unawaited(_sayPage());
      case VoiceCommand.ask:
        _wonderingUntil = DateTime.now().add(const Duration(seconds: 25));
        unawaited(_say(_persian ? 'چه می‌خواهید بدانید؟' : 'What do you want to know?'));
      case VoiceCommand.ingredients:
        unawaited(_say(_ingredientsAloud()));
      case VoiceCommand.timer:
        final times = _page == 0 ? const <StepTime>[] : timesIn(_stepText(_page));
        unawaited(times.isEmpty ? _askTime() : _setTimer(times.first.duration));
      case VoiceCommand.stopTimer:
        final timers = CookTimers.instance.timers;
        if (timers.isEmpty) {
          unawaited(_say(_persian ? 'تایمری روشن نیست.' : 'No timer is running.'));
        } else {
          unawaited(CookTimers.instance.cancel(timers.first));
          unawaited(_say(_persian ? 'خاموش شد.' : "It's off."));
        }
      case VoiceCommand.stop:
        break;
    }
  }

  /// Starts a timer when what was heard gives a time. Only once the person is done: "twenty" may become "twenty five".
  bool _takeTime(Heard heard, Duration? Function(String text) read) {
    if (!heard.finished) return false;
    for (final text in heard.texts) {
      final time = read(text);
      if (time == null) continue;
      _ear.answered(heard);
      _tookIn(heard, text, 'timer for ${shortTime(time)}');
      _interrupt();
      unawaited(_setTimer(time));
      return true;
    }
    return false;
  }

  /// A command was understood: be quiet at once, forget the words, listen for the next one.
  void _interrupt() {
    _turn++;
    _endAsking();
    _wonderingUntil = DateTime(2000);
    if (_speaking) _quietSince = DateTime.now();
    _speaking = false;
    unawaited(Native.quiet());
    _listen(fresh: true);
  }

  void _tookIn(Heard heard, String text, String as) {
    final others = heard.texts.where((t) => t != text).take(4).join('", "');
    AppLog.info('Hands-free: heard "$text" → $as', details: [
      _where,
      _speaking ? 'while reading aloud' : (_fetching ? 'while the voice was on its way' : 'while quiet'),
      if (others.isNotEmpty) 'other guesses: "$others"',
    ].join(' · '));
  }

  /// Something was said that isn't a command. Short things go in this phone's log, as they are what a command that
  /// wasn't understood looks like; a conversation isn't written down.
  void _missed(Heard heard, String reading) {
    final text = heard.texts.first;
    if (isEcho(text, reading)) return;
    final words = text.trim().split(RegExp(r'\s+')).length;
    if (reading.isEmpty || !_speaking) {
      AppLog.info(words <= 3 ? 'Hands-free: heard "$text", not a command' : 'Hands-free: heard $words words, not a command', details: _where);
    }
    if (!_askingTime || _speaking || words > 6) return;
    _notUnderstood++;
    if (_notUnderstood < 2) {
      unawaited(_say(_howLongAgain));
    } else {
      setState(_endAsking);
      showMessage(context, 'Tap "Set a timer" to pick a time.');
    }
  }

  String get _howLong => _persian ? 'چند دقیقه؟' : 'How many minutes?';
  String get _howLongAgain => _persian ? 'متوجه نشدم. چند دقیقه؟' : "I didn't catch that. How many minutes?";

  Future<void> _askTime() async {
    setState(() => _askingTime = true);
    _notUnderstood = 0;
    _stopAsking = Timer(const Duration(seconds: 40), () {
      if (mounted) setState(_endAsking);
    });
    await _say(_howLong);
  }

  void _endAsking() {
    _askingTime = false;
    _stopAsking?.cancel();
    _stopAsking = null;
  }

  Future<void> _setTimer(Duration time) async {
    if (!await startTimer(context, _timerLabel, time)) return;
    if (!mounted || !_handsFree) return;
    // the time is said back, so a "fifteen" heard as "fifty" is noticed
    final words = timeInWords(time, persian: _persian);
    await _say(_persian ? '$words، از همین حالا.' : '$words, starting now.');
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
    // no command in it: the phone would hear itself say "next"
    return _persian
        ? '${widget.recipe.title}. مواد را آماده کنید. گوشم با شماست.'
        : widget.language == 'en'
            ? "${widget.recipe.title}. Get your ingredients ready. I'm listening."
            : widget.recipe.title;
  }

  /// Reads [text] aloud, listening all the while.
  Future<void> _say(String text) async {
    final turn = ++_turn;
    bool gone() => !_handsFree || turn != _turn;
    final what = '$_where, ${text.length} characters';
    if (_speaking) _quietSince = DateTime.now();
    unawaited(Native.quiet());
    _listen();
    setState(() {
      _speaking = false;
      _fetching = true;
    });
    final state = AppScope.read(context);
    final voice = state.aiEnabled ? _voice ??= StepVoice(state.api, widget.recipe.id, widget.language) : null;
    final fetching = Stopwatch()..start();
    // a new recipe's first step takes a few seconds; after that the next one is fetched while this one is read
    final sound = await voice?.fetch(text).timeout(const Duration(seconds: 15), onTimeout: () => null);
    if (!mounted || gone()) return;
    if (voice != null) {
      if (_page < _pageCount - 1) unawaited(voice.fetch(_pageAloud(_page + 1)));
      if (widget.language == 'en' || _persian) unawaited(voice.fetch(_howLong)); // so "timer" is answered at once
    }
    final waited = '${(fetching.elapsedMilliseconds / 1000).toStringAsFixed(1)} s';
    setState(() {
      _fetching = false;
      _speaking = true;
      _reading = text;
    });
    AppLog.info(
      sound == null ? "Reading aloud with the phone's own voice" : 'Reading aloud with the AI voice',
      details: '$what · ${sound == null ? (voice == null ? 'no AI on the server' : 'no AI voice after $waited') : '${sound.length ~/ 1024} KB, ready after $waited'}',
    );
    var how = sound == null ? 'error' : await Native.play(sound);
    if (!mounted || gone()) return;
    if (how == 'error') {
      if (sound != null) AppLog.warning("The AI voice's sound wouldn't play, using the phone's own", details: what);
      how = await Native.speak(text, widget.language);
    }
    if (!mounted || gone()) return;
    if (how == 'no-voice' && !_toldNoVoice) {
      _toldNoVoice = true;
      final language = recipeLanguages[widget.language] ?? widget.language;
      AppLog.warning('This phone has no $language voice, so nothing is read aloud');
      showMessage(context, 'Your phone has no $language voice, so it only listens. Translate the recipe to English to have it read aloud.');
    }
    setState(() {
      _speaking = false;
      _quietSince = DateTime.now();
    });
  }

  String get _hint {
    if (_askingTime) return _persian ? 'چند دقیقه؟ یک عدد بگویید.' : 'How many minutes? Say a number.';
    if (_thinking) return _persian ? 'در حال فکر کردن' : 'Looking for the answer';
    final smart = AppScope.read(context).aiEnabled;
    if (_persian) return 'هر وقت خواستید بگویید: بعدی، قبلی، دوباره، تایمر، مواد، ${smart ? 'سوال، ' : ''}بس';
    return 'Say any time: next, back, repeat, timer, ingredients, ${smart ? '"ask" and a question, ' : ''}or stop';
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
                  AppLog.info('Cooking: $_where');
                  unawaited(_toWrist());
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
                  if (_page > 0) ?SeeIt.of(widget.recipe, _page - 1, _stepText(_page), onOpen: _handsFree ? _stopHandsFree : null),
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
                  if (AppScope.of(context).aiEnabled)
                    ActionChip(
                      key: const ValueKey('ask'),
                      avatar: const Icon(Icons.contact_support_outlined, size: 20),
                      label: const Text('Ask'),
                      onPressed: () {
                        if (_handsFree) _stopHandsFree();
                        showAsk(context, _asking);
                      },
                    ),
                ],
              ),
            ),
            if (_handsFree)
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 4, 20, 4),
                child: Text(
                  _fetching || _thinking ? '$_hint…' : _hint,
                  key: const ValueKey('hands-free-hint'),
                  textAlign: TextAlign.center,
                  textDirection: _persian ? TextDirection.rtl : null,
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: _askingTime ? theme.colorScheme.primary : theme.colorScheme.onSurfaceVariant,
                    fontWeight: _askingTime ? FontWeight.w700 : null,
                  ),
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
