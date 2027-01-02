import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/categories.dart';
import '../util/eating.dart';
import '../util/diets.dart';
import '../util/foreground.dart';
import '../util/format.dart';
import '../util/ingredient_icons.dart';
import '../util/ingredients.dart';
import '../util/step_amounts.dart';
import '../util/units.dart';
import '../widgets/common.dart';
import '../widgets/cooked.dart';
import '../widgets/language_switch.dart';
import '../widgets/nutrition_card.dart';
import '../widgets/print_page.dart';
import '../widgets/see_it.dart';
import '../widgets/timer_sheet.dart';
import '../widgets/timers_bar.dart';
import '../widgets/translate_sheet.dart';
import 'cook_screen.dart';
import 'recipe_actions.dart';
import 'video_screen.dart';

part 'recipe_screen_parts.dart';

/// One recipe: the photo or video across the top, then ingredients you can scale and pick, the steps, and notes.
class RecipeScreen extends StatefulWidget {
  const RecipeScreen({super.key, required this.recipeId});

  final int recipeId;

  @override
  State<RecipeScreen> createState() => _RecipeScreenState();
}

class _RecipeScreenState extends State<RecipeScreen> {
  Recipe? _recipe;

  /// The translation being read, and its language; null for the recipe as written.
  Map<String, dynamic>? _told;
  String? _language;

  /// The language it's being translated into right now, and whether it was opened the way it was left.
  String? _translating;
  bool _opened = false;
  String? _error;
  int? _servings;
  double _multiplier = 1;
  final Set<int> _picked = {};
  int _section = 0;

  static const _multipliers = [0.5, 1.0, 1.5, 2.0, 3.0, 4.0];

  /// Working out each ingredient's weight (the nutrition estimate), so spoons and cups can show in grams.
  bool _weighing = false;
  bool _checkingWeights = false;
  Timer? _weighPoll;

  /// Looking for each step in the video: the server can and nobody did yet, or it's busy with it.
  bool _canFind = false;
  bool _finding = false;
  Timer? _findPoll;

  /// A recipe that was just saved is still being looked through; one from before can be, with a tap.
  Future<void> _checkMoments({bool told = false}) async {
    final recipe = _recipe;
    final state = AppScope.read(context);
    if (recipe == null || recipe.video == null || recipe.steps.isEmpty || recipe.moments != null || !state.aiEnabled) return;
    Map answer;
    try {
      answer = await state.api.get('/api/recipes/${recipe.id}/moments') as Map;
    } catch (_) {
      if (_finding) _findAgainSoon(told); // a missed check; a server from before this feature is simply not asked again
      return;
    }
    if (!mounted) return;
    final working = answer['status'] == 'working';
    setState(() {
      _finding = working;
      _canFind = !working;
    });
    if (working) return _findAgainSoon(true);
    if (answer['moments'] is List) await _load();
    if (told && mounted && '${answer['message'] ?? ''}'.isNotEmpty) showMessage(context, '${answer['message']}');
  }

  void _findAgainSoon(bool told) {
    _findPoll?.cancel();
    _findPoll = Timer(const Duration(seconds: 3), () {
      if (!mounted) return;
      appInForeground ? unawaited(_checkMoments(told: told)) : _findAgainSoon(told);
    });
  }

  Future<void> _findMoments() async {
    setState(() => _finding = true);
    try {
      await AppScope.read(context).api.post('/api/recipes/${widget.recipeId}/moments', const {});
      if (mounted) await _checkMoments(told: true);
    } catch (e) {
      if (!mounted) return;
      setState(() => _finding = false);
      showError(context, e);
    }
  }

  @override
  void dispose() {
    _findPoll?.cancel();
    _weighPoll?.cancel();
    super.dispose();
  }

  /// Metric or US needs each ingredient's weight for spoons and cups of things the app can't weigh itself:
  /// the nutrition estimate has them, so it's worked out once, in the background, when there isn't one yet.
  Future<void> _weighIfNeeded() async {
    final recipe = _recipe;
    final state = AppScope.read(context);
    if (recipe == null || _weighing || recipe.nutritionEstimate != null || recipe.ingredients.isEmpty) return;
    if (!state.aiEnabled || state.units == Units.asWritten) return;
    setState(() => _weighing = true);
    try {
      await state.api.post('/api/recipes/${recipe.id}/nutrition', const {});
    } catch (_) {
      if (mounted) setState(() => _weighing = false);
      return;
    }
    _weighPoll?.cancel();
    _weighPoll = Timer.periodic(const Duration(seconds: 2), (_) {
      if (appInForeground) _checkWeights();
    });
  }

  Future<void> _checkWeights() async {
    if (_checkingWeights || !mounted) return;
    _checkingWeights = true;
    try {
      final data = await AppScope.read(context).api.get('/api/recipes/${widget.recipeId}/nutrition') as Map;
      final status = data['status'];
      if (status == 'done' || status == 'failed' || status == 'idle') {
        _weighPoll?.cancel();
        if (status == 'done') await _load();
        if (mounted) setState(() => _weighing = false);
      }
    } catch (_) {
      // a missed check is fine: the next one comes in two seconds
    } finally {
      _checkingWeights = false;
    }
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    if (!mounted) return;
    try {
      final data = await AppScope.read(context).api.get('/api/recipes/${widget.recipeId}');
      if (!mounted) return;
      final recipe = Recipe.fromJson(Map<String, dynamic>.from(data as Map));
      final state = AppScope.read(context);
      setState(() {
        final wish = _opened ? _language : state.readingOf(recipe.id);
        _opened = true;
        // one the server doesn't keep (made with your own AI, of somebody else's recipe) stays while the words are the same;
        // edited since it was translated: back to the original, which has the change
        final told = wish == null ? null : recipe.told[wish] ?? (_recipe?.sameWords(recipe) == true ? _told : null);
        _told = told;
        _language = told == null ? null : wish;
        _recipe = recipe;
        _servings ??= recipe.servings;
        _error = null;
      });
      unawaited(_weighIfNeeded());
      if (!_finding) unawaited(_checkMoments());
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString());
    }
  }

  double get _factor {
    final recipe = _recipe;
    if (recipe == null) return 1;
    if (recipe.servings != null && recipe.servings! > 0 && _servings != null) return _servings! / recipe.servings!;
    return _multiplier;
  }

  void _changeAmount(int direction) {
    final recipe = _recipe;
    if (recipe == null) return;
    setState(() {
      if (recipe.servings != null && _servings != null) {
        final next = _servings! + direction;
        _servings = next < 1 ? 1 : (next > 99 ? 99 : next);
      } else {
        final index = _multipliers.indexOf(_multiplier) + direction;
        final next = index < 0 ? 0 : (index >= _multipliers.length ? _multipliers.length - 1 : index);
        _multiplier = _multipliers[next];
      }
    });
  }

  Future<void> _mark(Future<dynamic> Function(String path) ask) async {
    final recipe = _recipe;
    if (recipe == null) return;
    final state = AppScope.read(context);
    try {
      final marks = await ask('/api/recipes/${recipe.id}') as Map;
      if (!mounted) return;
      setState(() => _recipe = _recipe?.withMarks(Map<String, dynamic>.from(marks)));
      state.recipesChanged();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  Future<void> _favourite() async {
    final on = !(_recipe?.favourite ?? false);
    final api = AppScope.read(context).api;
    await _mark((path) => api.put('$path/mark', {'favourite': on}));
  }

  Future<void> _editNote() async {
    final note = await askText(
      context,
      title: 'Your note',
      action: 'Save',
      initial: _recipe?.myNote ?? '',
      hint: 'Less salt next time',
      maxLines: 6,
      allowEmpty: true,
    );
    if (note == null || !mounted) return;
    final api = AppScope.read(context).api;
    await _mark((path) => api.put('$path/mark', {'note': note}));
  }

  Future<void> _cookedIt() async {
    final api = AppScope.read(context).api;
    final before = _recipe?.cooked ?? 0;
    await _mark((path) => api.post('$path/cooked'));
    final recipe = _recipe;
    // straight on to the stars and a photo, while it's on the table
    if (mounted && recipe != null && recipe.cooked > before && recipe.cooks.isNotEmpty) await _openCook(recipe.cooks.first, fresh: true);
  }

  Future<void> _openCook(Cook cook, {bool fresh = false}) {
    final state = AppScope.read(context);
    return showCook(context, recipeId: widget.recipeId, cook: cook, fresh: fresh, onMarks: (marks) {
      if (mounted) setState(() => _recipe = _recipe?.withMarks(marks));
      state.recipesChanged();
    });
  }

  /// First time: counted straight away. After that: when it was last, once more, or take the last one back.
  Future<void> _cooked() async {
    final recipe = _recipe;
    if (recipe == null) return;
    if (recipe.cooked == 0) {
      await _cookedIt();
      return;
    }
    final picked = await openSheet<String>(context, (sheet) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 2),
                child: Text(cookedTimes(recipe.cooked), style: Theme.of(sheet).textTheme.headlineSmall),
              ),
              if (recipe.lastCooked != null)
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
                  child: Text('Last time: ${dayLabel(recipe.lastCooked!)}', style: Theme.of(sheet).textTheme.bodySmall),
                ),
              SheetOption(icon: Icons.add_rounded, label: 'I cooked it again', onTap: () => Navigator.pop(sheet, 'again')),
              if (recipe.cooks.isNotEmpty)
                SheetOption(icon: Icons.star_outline_rounded, label: 'Stars and photo of the last time', onTap: () => Navigator.pop(sheet, 'last')),
              SheetOption(icon: Icons.undo_rounded, label: 'Take the last one back', onTap: () => Navigator.pop(sheet, 'undo')),
              const SizedBox(height: 12),
            ],
          ),
        ));
    if (picked == null || !mounted) return;
    if (picked == 'again') {
      await _cookedIt();
    } else if (picked == 'last') {
      await _openCook(recipe.cooks.first);
    } else {
      final api = AppScope.read(context).api;
      await _mark((path) => api.delete('$path/cooked'));
    }
  }

  /// On paper as it is on the screen: these amounts, units and language.
  Future<void> _print(Recipe recipe) async {
    final units = AppScope.read(context).units;
    final weights = {for (final item in recipe.nutritionEstimate?.items ?? const <NutritionItem>[]) item.text: item.grams};
    await printPage(context, '/api/recipes/${recipe.id}/print', {
      'title': recipe.title,
      'description': recipe.description,
      'notes': recipe.notes,
      'servings': recipe.servings != null && _servings != null ? 'Serves $_servings' : (_multiplier == 1 ? '' : '${formatAmount(_multiplier, null)}× the recipe'),
      'ingredients': [for (final line in recipe.ingredients) showIngredient(line.text, factor: _factor, units: units, grams: weights[line.text])],
      'steps': [for (final line in recipe.steps) showStep(line.text, factor: _factor, units: units)],
    });
  }

  Future<void> _translate() async {
    final recipe = _recipe;
    if (recipe == null) return;
    final picked = await pickTranslation(context, recipe, _language);
    if (picked == null || !mounted) return;
    final (language, told) = picked;
    _read(recipe, told == null ? null : language, told);
  }

  /// Shows [recipe] in [language], or as it was written, and opens it that way the next time.
  void _read(Recipe recipe, String? language, Map<String, dynamic>? told) {
    // edited meanwhile: this isn't what it says any more
    if (_recipe?.sameWords(recipe) != true) return;
    setState(() {
      _language = language;
      _told = told;
      if (language != null && told != null) _recipe = _recipe!.withTranslation(language, told);
    });
    unawaited(AppScope.read(context).readsIn(recipe.id, language));
  }

  /// From the switch above the ingredients and steps.
  Future<void> _readIn(String? language) async {
    final recipe = _recipe;
    if (recipe == null || _translating != null) return;
    if (language == null) return _read(recipe, null, null);
    setState(() => _translating = language);
    try {
      final told = await translated(AppScope.read(context).api, recipe, language);
      if (mounted) _read(recipe, language, told);
    } catch (e) {
      if (mounted) showError(context, e);
    } finally {
      if (mounted) setState(() => _translating = null);
    }
  }

  /// The language offered beside the one it was written in, or null when it's in yours already.
  String? _otherLanguage(Recipe recipe, AppState state) {
    if (_translating ?? _language case final now?) return now;
    final mine = recipeLanguages.containsKey(state.myLanguage) ? state.myLanguage : 'en';
    if (recipe.translations.contains(mine)) return mine;
    if (state.aiEnabled && recipe.language.isNotEmpty && recipe.language != mine) return mine;
    return recipe.translations.where(recipeLanguages.containsKey).firstOrNull;
  }

  Future<void> _cook(Recipe shown) async {
    final finished = await Navigator.of(context).push<bool>(MaterialPageRoute(
      builder: (_) => CookScreen(recipe: shown, factor: _factor, language: _language ?? languageOf(_recipe ?? shown)),
    ));
    if (finished != true || !mounted) return;
    showOffer(ScaffoldMessenger.of(context), 'Did you cook it?', label: 'I cooked it', onPressed: _cookedIt);
  }

  void _replace(Recipe recipe) {
    if (!mounted) return; // taken back from another page
    setState(() {
      _recipe = recipe;
      _told = null; // its words changed, so the translation no longer fits
      _language = null;
    });
    AppScope.read(context).recipesChanged();
  }

  @override
  Widget build(BuildContext context) {
    final original = _recipe;
    if (original == null) {
      return Scaffold(
        appBar: AppBar(),
        body: Center(
          child: _error == null
              ? const CircularProgressIndicator()
              : EmptyState(
                  icon: Icons.cloud_off_outlined,
                  title: "Can't open this recipe",
                  message: _error!,
                  action: OutlinedButton(onPressed: _load, child: const Text('Try again')),
                ),
        ),
      );
    }
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final state = AppScope.of(context);
    // what is read: the translation when one is picked. What is changed is always the recipe itself.
    final recipe = _told == null ? original : original.inLanguage(_told!);
    final actions = RecipeActions(context: context, recipe: original, onChanged: _replace, onReload: _load, language: _language, onPrint: () => _print(recipe));
    final other = _otherLanguage(original, state);
    final estimate = recipe.nutritionEstimate;
    // the nutrition for what is being cooked: the servings picked, or the whole recipe times the multiplier
    final cooking = estimate?.forCooking(factor: _factor, servings: recipe.servings != null ? _servings : null);
    const sections = ['Ingredients', 'Steps', 'Notes'];
    final section = _section;
    final hasPicture = recipe.image != null || recipe.video != null;
    final canCook = recipe.steps.isNotEmpty || recipe.ingredients.isNotEmpty;
    final List<Widget> sectionBody;
    if (section == 0) {
      sectionBody = _ingredientsSection(recipe, theme);
    } else if (section == 1) {
      sectionBody = _stepsSection(recipe, theme);
    } else {
      sectionBody = _notesSection(recipe, theme);
    }
    return Scaffold(
      body: CustomScrollView(
        slivers: [
          SliverAppBar(
            expandedHeight: hasPicture ? 430 : 120,
            pinned: true,
            stretch: true,
            backgroundColor: scheme.surface,
            surfaceTintColor: Colors.transparent,
            foregroundColor: Colors.white,
            iconTheme: const IconThemeData(color: Colors.white),
            actionsIconTheme: const IconThemeData(color: Colors.white),
            leading: const _RoundButton(child: BackButton()),
            actions: [
              _RoundButton(
                child: IconButton(
                  key: const ValueKey('favourite'),
                  tooltip: recipe.favourite ? 'Take out of favourites' : 'Favourite',
                  icon: Icon(recipe.favourite ? Icons.favorite_rounded : Icons.favorite_border_rounded),
                  color: recipe.favourite ? const Color(0xFFFF8A80) : Colors.white,
                  onPressed: _favourite,
                ),
              ),
              _RoundButton(child: IconButton(tooltip: 'Share', icon: const Icon(Icons.ios_share), onPressed: actions.share)),
              _RoundButton(child: actions.moreMenu()),
              const SizedBox(width: 8),
            ],
            flexibleSpace: FlexibleSpaceBar(
              stretchModes: const [StretchMode.zoomBackground],
              background: _Hero(
                image: recipe.image,
                onPlay: recipe.video == null
                    ? null
                    : () {
                        if (!canPlay(context)) return;
                        Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => VideoScreen(recipeId: recipe.id, url: state.api.imageUrl(recipe.video))));
                      },
              ),
            ),
          ),
          SliverToBoxAdapter(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 4, 20, 0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _SourceLine(recipe: recipe),
                  const SizedBox(height: 12),
                  _FullWidthText(recipe.title, style: theme.textTheme.headlineMedium),
                  if (recipe.description.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    _FullWidthText(recipe.description, style: theme.textTheme.bodyMedium?.copyWith(color: scheme.onSurfaceVariant)),
                  ],
                  _Facts(recipe: recipe),
                  if (estimate != null || state.aiEnabled) ...[
                    const SizedBox(height: 18),
                    _Nutrition(
                      // without its biggest ingredients the numbers would be far too low
                      estimate: estimate == null || estimate.leftOut.isNotEmpty ? null : cooking,
                      onTap: () => showNutrition(
                        context,
                        recipeId: recipe.id,
                        existing: estimate,
                        canWorkOut: state.aiEnabled,
                        onMade: _load,
                        factor: _factor,
                        servings: recipe.servings != null ? _servings : null,
                        units: state.units,
                      ),
                    ),
                  ],
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 16,
                    children: [
                      if (categoryNames[recipe.category] case final name?)
                        _Tag(picture: categoryPicture(recipe.category), label: name, onTap: recipe.canEdit ? actions.chooseCategory : null),
                      if (recipe.diets case final diets?) ...[
                        for (final diet in diets.take(3))
                          _Tag(picture: dietPicture(diet), label: dietNames[diet]!, onTap: recipe.canEdit ? actions.chooseDiets : null),
                        if (diets.length > 3)
                          _Tag(label: '${diets.length - 3} more', quiet: true, onTap: recipe.canEdit ? actions.chooseDiets : null)
                        else if (diets.isEmpty && recipe.canEdit)
                          _Tag(label: 'Diets', quiet: true, onTap: actions.chooseDiets),
                      ],
                    ],
                  ),
                  const SizedBox(height: 10),
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _RoundAction(icon: Icons.calendar_month_outlined, tint: _Tint.plan, label: 'Plan it', onTap: actions.addToPlan),
                      _RoundAction(icon: Icons.folder_outlined, tint: _Tint.folder, label: 'Folder', onTap: actions.chooseFolders),
                      _RoundAction(
                        icon: Icons.outdoor_grill_outlined,
                        tint: _Tint.cooked,
                        label: recipe.cooked == 0 ? 'I cooked it' : '${cookedTimes(recipe.cooked)}${recipe.stars == null ? '' : ', ${starsText(recipe.stars)} ★'}',
                        onTap: _cooked,
                      ),
                      if (state.aiEnabled)
                        _RoundAction(icon: Icons.savings_outlined, tint: _Tint.cheaper, label: 'Cheaper', hint: 'Make it cheaper', onTap: actions.makeCheaper),
                    ],
                  ),
                  const SizedBox(height: 16),
                  _Sections(labels: sections, selected: section, onSelect: (index) => setState(() => _section = index)),
                  const SizedBox(height: 8),
                  if (state.aiEnabled || other != null)
                    LanguageSwitch(
                      written: original.language,
                      other: other,
                      showing: _language,
                      working: _translating != null,
                      onPick: _readIn,
                      onMore: _translate,
                    ),
                  ...sectionBody,
                  const SizedBox(height: 32),
                ],
              ),
            ),
          ),
        ],
      ),
      bottomNavigationBar: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const TimersBar(),
          _CookBar(
        picked: _picked.length,
        onGroceries: () async {
          final added = await actions.addToGroceries(_factor, _picked.isEmpty ? null : (_picked.toList()..sort()));
          if (added && mounted) setState(_picked.clear);
        },
        onClearPicks: () => setState(_picked.clear),
        onCook: canCook ? () => _cook(recipe) : null,
          ),
        ],
      ),
    );
  }

  Future<void> _fill(Recipe recipe) async {
    try {
      await RecipeActions(context: context, recipe: recipe, onChanged: _replace, onReload: _load).fill();
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  List<Widget> _ingredientsSection(Recipe recipe, ThemeData theme) {
    final scheme = theme.colorScheme;
    final units = AppScope.of(context).units;
    // what each line weighs, when the nutrition estimate worked it out: lets cups of anything become grams
    final weights = {for (final item in recipe.nutritionEstimate?.items ?? const <NutritionItem>[]) item.text: item.grams};
    // the pictures know foods by their English name, which a recipe in another language can have from its translation or nutrition
    final foods = {for (final item in recipe.nutritionEstimate?.items ?? const <NutritionItem>[]) item.text: item.food};
    final english = Recipe.lines(_recipe?.told['en']?['ingredients']);
    final label = recipe.servings != null && _servings != null
        ? '$_servings serving${_servings == 1 ? '' : 's'}'
        : '${formatAmount(_multiplier, null)}×';
    final widgets = <Widget>[
      Row(
        children: [
          Expanded(
            child: Text(
              recipe.ingredients.isEmpty
                  ? ''
                  : (_picked.isEmpty ? 'Tap items to pick only some for your grocery list.' : '${_picked.length} picked for your grocery list.'),
              style: theme.textTheme.bodySmall,
            ),
          ),
          const SizedBox(width: 12),
          _AmountStepper(label: label, onChange: _changeAmount),
        ],
      ),
      if (recipe.ingredients.isNotEmpty) ...[
        const SizedBox(height: 12),
        SizedBox(
          width: double.infinity,
          child: SegmentedButton<Units>(
            key: const ValueKey('units-switch'),
            showSelectedIcon: false,
            segments: const [
              ButtonSegment(value: Units.asWritten, label: Text('As written')),
              ButtonSegment(value: Units.metric, label: Text('Metric')),
              ButtonSegment(value: Units.us, label: Text('US')),
            ],
            selected: {units},
            onSelectionChanged: (picked) async {
              await AppScope.read(context).setUnits(picked.first);
              unawaited(_weighIfNeeded());
            },
          ),
        ),
        if (_weighing)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text('Weighing the ingredients so spoons and cups can show in grams…', style: theme.textTheme.bodySmall),
          ),
      ],
    ];
    if (recipe.ingredients.isEmpty) {
      widgets.add(Padding(
        padding: const EdgeInsets.only(top: 20),
        child: Text('No ingredients in this recipe yet.', style: theme.textTheme.bodyMedium?.copyWith(color: scheme.onSurfaceVariant)),
      ));
      if (recipe.canEdit) {
        widgets.add(Padding(
          padding: const EdgeInsets.only(top: 12),
          child: Text(
            'Did they send it to you in a message? Copy it or take screenshots, and put it in here. The video and photo stay.',
            style: theme.textTheme.bodyMedium,
          ),
        ));
        widgets.add(Padding(
          padding: const EdgeInsets.only(top: 12),
          child: Wrap(spacing: 12, runSpacing: 8, children: [
            FilledButton.icon(onPressed: () => _fill(recipe), icon: const Icon(Icons.content_paste), label: const Text('Paste the recipe')),
            if (recipe.sourceUrl.isNotEmpty)
              OutlinedButton.icon(onPressed: () => Native.openUrl(recipe.sourceUrl), icon: const Icon(Icons.open_in_new), label: const Text('Open the post')),
          ]),
        ));
      }
      return widgets;
    }
    final groups = <(String?, List<int>)>[];
    for (var i = 0; i < recipe.ingredients.length; i++) {
      final group = recipe.ingredients[i].group;
      if (groups.isNotEmpty && groups.last.$1 == group) {
        groups.last.$2.add(i);
      } else {
        groups.add((group, [i]));
      }
    }
    for (final (group, indexes) in groups) {
      if (group != null && group.isNotEmpty) {
        widgets.add(Padding(
          padding: const EdgeInsets.only(top: 20, bottom: 8),
          child: _FullWidthText(group, style: theme.textTheme.titleMedium?.copyWith(color: scheme.tertiary)),
        ));
      } else {
        widgets.add(const SizedBox(height: 14));
      }
      widgets.add(_Card(
        padding: const EdgeInsets.symmetric(horizontal: 14),
        child: Column(
          children: [
            for (var n = 0; n < indexes.length; n++)
              _IngredientRow(
                text: showIngredient(
                  recipe.ingredients[indexes[n]].text,
                  factor: _factor,
                  units: units,
                  grams: weights[recipe.ingredients[indexes[n]].text],
                ),
                alsoCalled: [
                  if (indexes[n] < english.length) english[indexes[n]].text,
                  foods[recipe.ingredients[indexes[n]].text] ?? '',
                ],
                picked: _picked.contains(indexes[n]),
                divider: n < indexes.length - 1,
                onTap: () => setState(() {
                  final index = indexes[n];
                  if (!_picked.remove(index)) _picked.add(index);
                }),
              ),
          ],
        ),
      ));
    }
    return widgets;
  }

  List<Widget> _stepsSection(Recipe recipe, ThemeData theme) {
    final scheme = theme.colorScheme;
    final units = AppScope.of(context).units;
    if (recipe.steps.isEmpty) {
      return [Text('No steps in this recipe yet.', style: theme.textTheme.bodyMedium?.copyWith(color: scheme.onSurfaceVariant))];
    }
    final widgets = <Widget>[
      if (recipe.moments == null && _finding)
        Padding(
          padding: const EdgeInsets.only(bottom: 14),
          child: Row(
            children: [
              const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2.5)),
              const SizedBox(width: 12),
              Expanded(child: Text('Finding each step in the video. You can keep reading.', style: theme.textTheme.bodySmall)),
            ],
          ),
        )
      else if (recipe.moments == null && _canFind)
        Padding(
          padding: const EdgeInsets.only(bottom: 14),
          child: OutlinedButton.icon(
            key: const ValueKey('find-moments'),
            style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(50)),
            onPressed: _findMoments,
            icon: const Icon(Icons.play_circle_outline_rounded),
            label: const Text('Find each step in the video'),
          ),
        ),
    ];
    String? group;
    for (var i = 0; i < recipe.steps.length; i++) {
      final step = recipe.steps[i];
      if (step.group != group) {
        group = step.group;
        if (group != null && group.isNotEmpty) {
          widgets.add(Padding(
            padding: EdgeInsets.only(top: i == 0 ? 0 : 10, bottom: 10),
            child: _FullWidthText(group, style: theme.textTheme.titleMedium?.copyWith(color: scheme.tertiary)),
          ));
        }
      }
      widgets.add(Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: _Card(
          padding: const EdgeInsets.fromLTRB(14, 14, 16, 16),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 32,
                height: 32,
                alignment: Alignment.center,
                decoration: BoxDecoration(color: scheme.primaryContainer, shape: BoxShape.circle),
                child: Text(
                  '${i + 1}',
                  style: TextStyle(fontFamily: titleFont, fontWeight: FontWeight.w800, fontSize: 15, color: scheme.onPrimaryContainer),
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.only(top: 4),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SizedBox(
                        width: double.infinity,
                        child: Text(
                          showStep(step.text, factor: _factor, units: units),
                          textDirection: directionOf(step.text),
                          style: theme.textTheme.bodyLarge,
                        ),
                      ),
                      StepTimers(
                        step: step.text,
                        label: 'Step ${i + 1} · ${recipe.title}',
                        first: SeeIt.of(recipe, i, showStep(step.text, factor: _factor, units: units)),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ));
    }
    return widgets;
  }

  List<Widget> _notesSection(Recipe recipe, ThemeData theme) {
    final scheme = theme.colorScheme;
    final estimate = recipe.nutritionEstimate;
    return [
      _MyNote(note: recipe.myNote, onTap: _editNote),
      const SizedBox(height: 22),
      if (estimate != null) ...[
        NutritionCard(estimate: estimate.forCooking(factor: _factor, servings: recipe.servings != null ? _servings : null)),
        const SizedBox(height: 22),
      ],
      if (recipe.notes.isNotEmpty)
        _Card(
          padding: const EdgeInsets.all(16),
          child: _FullWidthText(recipe.notes, style: theme.textTheme.bodyLarge),
        ),
      if (recipe.nutrition.isNotEmpty) ...[
        const SizedBox(height: 22),
        Text('Nutrition', style: theme.textTheme.titleLarge),
        const SizedBox(height: 4),
        Text('Per serving, from the original recipe', style: theme.textTheme.bodySmall),
        const SizedBox(height: 12),
        _NutritionGrid(nutrition: recipe.nutrition),
      ],
      if (recipe.cooks.isNotEmpty) ...[
        const SizedBox(height: 22),
        CookTimes(cooks: recipe.cooks, onOpen: _openCook),
      ],
      if (recipe.folders.isNotEmpty) ...[
        const SizedBox(height: 22),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (final folder in recipe.folders)
              Chip(
                avatar: Icon(Icons.folder_outlined, size: 18, color: scheme.onSurface),
                label: Text(folder.name),
              ),
          ],
        ),
      ],
      if (!recipe.canEdit) ...[
        const SizedBox(height: 20),
        Text('Saved by ${recipe.ownerName}', style: theme.textTheme.bodySmall),
      ],
    ];
  }
}
