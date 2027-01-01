/// Data that comes back from the Dishstash server.
library;

import 'dart:convert';
import 'dart:math';

import '../util/categories.dart';
import '../util/diets.dart';

String _str(dynamic value) => value is String ? value : (value?.toString() ?? '');

String? _strOrNull(dynamic value) {
  if (value == null) return null;
  final text = value.toString();
  return text.isEmpty ? null : text;
}

int? _intOrNull(dynamic value) {
  if (value is num) return value.toInt();
  if (value is String) return int.tryParse(value);
  return null;
}

int _int(dynamic value) => _intOrNull(value) ?? 0;

bool _bool(dynamic value) => value == true;

List<Map<String, dynamic>> _maps(dynamic value) {
  if (value is! List) return const [];
  return value.whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList();
}

class User {
  User({required this.id, required this.username, required this.displayName, required this.isAdmin, this.mustChangePassword = false});

  factory User.fromJson(Map<String, dynamic> json) => User(
        id: _int(json['id']),
        username: _str(json['username']),
        displayName: _str(json['display_name']),
        isAdmin: _bool(json['is_admin']),
        mustChangePassword: _bool(json['must_change_password']),
      );

  final int id;
  final String username;
  final String displayName;
  final bool isAdmin;

  /// The admin made (or reset) this password: the app asks for the person's own before anything else.
  final bool mustChangePassword;

  Map<String, dynamic> toJson() => {
        'id': id,
        'username': username,
        'display_name': displayName,
        'is_admin': isAdmin,
        'must_change_password': mustChangePassword,
      };
}

/// One ingredient or one step. [group] is a heading such as "Sauce".
class Line {
  const Line(this.text, [this.group]);

  factory Line.fromJson(Map<String, dynamic> json) => Line(_str(json['text']), _strOrNull(json['group']));

  final String text;
  final String? group;

  Map<String, dynamic> toJson() => {'text': text, 'group': group};
}

/// A category this app knows; a newer server's own is "other".
String _category(Object? value) {
  final category = _str(value);
  return category.isEmpty || categoryNames.containsKey(category) ? category : 'other';
}

/// The diets this app knows, in its own order.
List<String> _diets(Object? value) => [
      for (final diet in dietNames.keys)
        if (value is List && value.contains(diet)) diet,
    ];

class RecipeSummary {
  RecipeSummary({
    required this.id,
    required this.title,
    this.image,
    this.sourceKind = 'manual',
    this.totalMinutes,
    this.hasVideo = false,
    this.ownerId = 0,
    this.addedByName = '',
    this.canRemove = false,
    this.favourite = false,
    this.cooked = 0,
    this.stars,
    this.serving,
    this.category = '',
    this.diets = const [],
  });

  factory RecipeSummary.fromJson(Map<String, dynamic> json) => RecipeSummary(
        id: _int(json['id']),
        title: _str(json['title']),
        image: _strOrNull(json['image']),
        sourceKind: _str(json['source_kind']).isEmpty ? 'manual' : _str(json['source_kind']),
        totalMinutes: _intOrNull(json['total_minutes']),
        hasVideo: _bool(json['has_video']),
        ownerId: _int(json['owner_id']),
        addedByName: _str(json['added_by_name']),
        canRemove: _bool(json['can_remove']),
        favourite: _bool(json['favourite']),
        cooked: _int(json['cooked']),
        stars: (json['stars'] as num?)?.toDouble(),
        serving: Serving.read(json['serving']),
        category: _category(json['category']),
        diets: _diets(json['diets']),
      );

  final int id;
  final String title;
  final String? image;
  final String sourceKind;
  final int? totalMinutes;
  final bool hasVideo;
  final int ownerId;
  final String addedByName;
  final bool canRemove;

  /// Yours alone, like [cooked]: how many times you said you cooked it.
  final bool favourite;
  final int cooked;

  /// The average of the stars you gave it.
  final double? stars;

  /// What one serving has in it, in a meal plan; null when that isn't known.
  final Serving? serving;

  /// The kind of dish: "rice", "sauce"… (util/categories.dart). Empty from a server that doesn't sort yet.
  final String category;

  /// The diets it fits: "keto", "vegan"… (util/diets.dart).
  final List<String> diets;
}

/// A recipe that uses something you have at home, and what it still needs.
class Serving {
  const Serving(this.kcal, this.protein, this.carbs, this.fat);

  static Serving? read(Object? json) => json is Map && json['kcal'] is num
      ? Serving((json['kcal'] as num).toDouble(), (json['protein'] as num?)?.toDouble(), (json['carbs'] as num?)?.toDouble(), (json['fat'] as num?)?.toDouble())
      : null;

  final double kcal;
  final double? protein, carbs, fat;
}

/// One time you cooked a recipe: how it turned out, and your own photo of it.
class Cook {
  const Cook(this.id, this.at, this.stars, this.photo);

  static List<Cook> list(Object? json) => [
        for (final cook in _maps(json))
          Cook(_int(cook['id']), DateTime.tryParse(_str(cook['cooked_at']))?.toLocal() ?? DateTime.now(), _intOrNull(cook['stars']), _strOrNull(cook['photo'])),
      ];

  final int id;
  final DateTime at;
  final int? stars;
  final String? photo;
}

class Cookable {
  Cookable(this.recipe, this.missing, this.missingIndexes, this.usesSoon);

  factory Cookable.fromJson(Map<String, dynamic> json) => Cookable(
        RecipeSummary.fromJson(json),
        [for (final name in (json['missing'] as List? ?? const [])) _str(name)],
        [for (final index in (json['missing_indexes'] as List? ?? const [])) _int(index)],
        [for (final name in (json['uses_soon'] as List? ?? const [])) _str(name)],
      );

  final RecipeSummary recipe;
  final List<String> missing;
  final List<int> missingIndexes;

  /// What it uses of the food that goes off soon.
  final List<String> usesSoon;
}

class FolderRef {
  FolderRef(this.id, this.name);

  final int id;
  final String name;
}

/// When a step is shown in the recipe's video.
class Moment {
  const Moment(this.from, this.to);

  static Moment? read(Object? value) {
    if (value is! Map || value['at'] is! num || value['to'] is! num) return null;
    Duration time(Object? seconds) => Duration(milliseconds: ((seconds! as num) * 1000).round());
    return Moment(time(value['at']), time(value['to']));
  }

  final Duration from;
  final Duration to;
}

/// One entry for each step, null for a step the video doesn't show; null when nobody looked yet.
List<Moment?>? momentsFrom(Object? value) => value is List ? value.map(Moment.read).toList() : null;

class Recipe {
  Recipe({
    required this.id,
    required this.title,
    this.description = '',
    this.image,
    this.video,
    this.sourceUrl = '',
    this.sourceKind = 'manual',
    this.author = '',
    this.servings,
    this.yieldsText = '',
    this.prepMinutes,
    this.cookMinutes,
    this.totalMinutes,
    this.ingredients = const [],
    this.steps = const [],
    this.nutrition = const {},
    this.nutritionEstimate,
    this.notes = '',
    this.shareToken,
    this.ownerId = 0,
    this.ownerName = '',
    this.canEdit = false,
    this.folders = const [],
    this.favourite = false,
    this.myNote = '',
    this.cooked = 0,
    this.lastCooked,
    this.cooks = const [],
    this.translations = const [],
    this.told = const {},
    this.language = '',
    this.category = '',
    this.categoryPicked = false,
    this.diets,
    this.dietsPicked = false,
    this.moments,
  });

  factory Recipe.fromJson(Map<String, dynamic> json) {
    final nutrition = <String, String>{};
    final rawNutrition = json['nutrition'];
    if (rawNutrition is Map) {
      rawNutrition.forEach((key, value) => nutrition[key.toString()] = value.toString());
    }
    return Recipe(
      id: _int(json['id']),
      title: _str(json['title']),
      description: _str(json['description']),
      image: _strOrNull(json['image']),
      video: _strOrNull(json['video']),
      sourceUrl: _str(json['source_url']),
      sourceKind: _str(json['source_kind']).isEmpty ? 'manual' : _str(json['source_kind']),
      author: _str(json['author']),
      servings: _intOrNull(json['servings']),
      yieldsText: _str(json['yields_text']),
      prepMinutes: _intOrNull(json['prep_minutes']),
      cookMinutes: _intOrNull(json['cook_minutes']),
      totalMinutes: _intOrNull(json['total_minutes']),
      ingredients: _maps(json['ingredients']).map(Line.fromJson).toList(),
      steps: _maps(json['steps']).map(Line.fromJson).toList(),
      nutrition: nutrition,
      nutritionEstimate: json['nutrition_estimate'] is Map
          ? NutritionEstimate.fromJson(Map<String, dynamic>.from(json['nutrition_estimate'] as Map))
          : null,
      notes: _str(json['notes']),
      shareToken: _strOrNull(json['share_token']),
      ownerId: _int(json['owner_id']),
      ownerName: _str(json['owner_name']),
      canEdit: _bool(json['can_edit']),
      folders: _maps(json['folders']).map((f) => FolderRef(_int(f['id']), _str(f['name']))).toList(),
      favourite: _bool(json['favourite']),
      myNote: _str(json['my_note']),
      cooked: _int(json['cooked']),
      lastCooked: DateTime.tryParse(_str(json['last_cooked']))?.toLocal(),
      cooks: Cook.list(json['cooks']),
      translations: [for (final code in (json['translations'] as List? ?? const [])) _str(code)],
      told: {
        if (json['told'] case final Map all)
          for (final MapEntry(:key, :value) in all.entries)
            if (value is Map) '$key': Map<String, dynamic>.from(value),
      },
      language: _str(json['language']),
      category: _category(json['category']),
      categoryPicked: _str(json['category_from']) == 'you',
      diets: json['diets'] is List ? _diets(json['diets']) : null,
      dietsPicked: _str(json['diets_from']) == 'you',
      moments: momentsFrom(json['step_moments']),
    );
  }

  /// The same recipe with your own marks as the server just answered them.
  Recipe withMarks(Map<String, dynamic> marks) => _copy(
        favourite: _bool(marks['favourite']),
        myNote: _str(marks['my_note']),
        cooked: _int(marks['cooked']),
        lastCooked: DateTime.tryParse(_str(marks['last_cooked']))?.toLocal(),
        cooks: Cook.list(marks['cooks']),
      );

  /// The recipe in another language, as the server's translation says it. The lines keep their order, so each
  /// one's weight from the nutrition estimate moves along to its translation.
  Recipe inLanguage(Map<String, dynamic> told) {
    final lines = _maps(told['ingredients']).map(Line.fromJson).toList();
    final words = {for (var i = 0; i < ingredients.length && i < lines.length; i++) ingredients[i].text: lines[i].text};
    return _copy(
      title: _str(told['title']),
      description: _str(told['description']),
      notes: _str(told['notes']),
      ingredients: lines,
      steps: _maps(told['steps']).map(Line.fromJson).toList(),
      nutritionEstimate: nutritionEstimate?.withWords(words),
      favourite: favourite,
      myNote: myNote,
      cooked: cooked,
      lastCooked: lastCooked,
    );
  }

  /// The lines in what the server sent, or none.
  static List<Line> lines(Object? json) => _maps(json).map(Line.fromJson).toList();

  /// The same recipe, which can now be read in this language too.
  Recipe withTranslation(String language, Map<String, dynamic> words) => _copy(
        translations: {...translations, language}.toList()..sort(),
        told: {...told, language: words},
        favourite: favourite,
        myNote: myNote,
        cooked: cooked,
        lastCooked: lastCooked,
      );

  /// Nothing in it reads differently from [other], so a translation of that one still fits.
  bool sameWords(Recipe other) {
    String words(Recipe recipe) =>
        jsonEncode([recipe.title, recipe.description, recipe.notes, for (final line in [...recipe.ingredients, ...recipe.steps]) ...[line.text, line.group]]);
    return words(this) == words(other);
  }

  Recipe _copy({
    String? title,
    String? description,
    String? notes,
    List<Line>? ingredients,
    List<Line>? steps,
    NutritionEstimate? nutritionEstimate,
    List<String>? translations,
    Map<String, Map<String, dynamic>>? told,
    List<Cook>? cooks,
    required bool favourite,
    required String myNote,
    required int cooked,
    required DateTime? lastCooked,
  }) =>
      Recipe(
        id: id,
        title: title ?? this.title,
        description: description ?? this.description,
        image: image,
        video: video,
        sourceUrl: sourceUrl,
        sourceKind: sourceKind,
        author: author,
        servings: servings,
        yieldsText: yieldsText,
        prepMinutes: prepMinutes,
        cookMinutes: cookMinutes,
        totalMinutes: totalMinutes,
        ingredients: ingredients ?? this.ingredients,
        steps: steps ?? this.steps,
        nutrition: nutrition,
        nutritionEstimate: nutritionEstimate ?? this.nutritionEstimate,
        notes: notes ?? this.notes,
        shareToken: shareToken,
        ownerId: ownerId,
        ownerName: ownerName,
        canEdit: canEdit,
        folders: folders,
        favourite: favourite,
        myNote: myNote,
        cooked: cooked,
        lastCooked: lastCooked,
        cooks: cooks ?? this.cooks,
        translations: translations ?? this.translations,
        told: told ?? this.told,
        language: language,
        category: category,
        categoryPicked: categoryPicked,
        diets: diets,
        dietsPicked: dietsPicked,
        moments: moments,
      );

  /// Where the video shows each step.
  final List<Moment?>? moments;

  Moment? momentOf(int step) => video != null && moments != null && step < moments!.length ? moments![step] : null;

  /// The kind of dish, and whether the owner picked it rather than the server.
  final String category;
  final bool categoryPicked;

  /// The diets it fits, and whether the owner picked them. Null from a server that doesn't work them out yet.
  final List<String>? diets;
  final bool dietsPicked;

  final int id;
  final String title;
  final String description;
  final String? image;

  /// The post's video saved on the server ("/videos/…"), so it plays in the app; null for other recipes.
  final String? video;
  final String sourceUrl;
  final String sourceKind;
  final String author;
  final int? servings;
  final String yieldsText;
  final int? prepMinutes;
  final int? cookMinutes;
  final int? totalMinutes;
  final List<Line> ingredients;
  final List<Line> steps;
  final Map<String, String> nutrition;

  /// Calories, protein, carbs and fat per serving worked out on the server; null until someone asks for it.
  final NutritionEstimate? nutritionEstimate;
  final String notes;
  final String? shareToken;
  final int ownerId;
  final String ownerName;
  final bool canEdit;
  final List<FolderRef> folders;

  /// Your own marks on the recipe: nobody else sees them.
  final bool favourite;
  final String myNote;
  final int cooked;
  final DateTime? lastCooked;

  /// Each time, the newest first. Empty from a server of before 1.44.
  final List<Cook> cooks;

  /// The average of the stars you gave it.
  double? get stars {
    final given = [for (final cook in cooks) ?cook.stars];
    return given.isEmpty ? null : given.fold(0, (sum, n) => sum + n) / given.length;
  }

  /// Languages it was already translated into ("fa"), which open without asking the AI.
  final List<String> translations;

  /// Its words in those languages. Empty from a server of before 1.38, which gives them one at a time.
  final Map<String, Map<String, dynamic>> told;

  /// The language it was written in ("de"), or empty when the server isn't sure.
  final String language;
}

class ImportJob {
  ImportJob({
    required this.id,
    required this.kind,
    required this.input,
    required this.status,
    required this.message,
    this.recipe,
  });

  factory ImportJob.fromJson(Map<String, dynamic> json) {
    final recipe = json['recipe'];
    return ImportJob(
      id: _str(json['id']),
      kind: _str(json['kind']),
      input: _str(json['input']),
      status: _str(json['status']),
      message: _str(json['message']),
      recipe: recipe is Map ? RecipeSummary.fromJson(Map<String, dynamic>.from(recipe)) : null,
    );
  }

  final String id;
  final String kind;
  final String input;
  final String status;
  final String message;
  final RecipeSummary? recipe;

  bool get busy => status == 'queued' || status == 'working';
  bool get failed => status == 'failed';
  bool get done => status == 'done';
}

class Person {
  Person({required this.id, required this.displayName, required this.username, required this.isOwner});

  factory Person.fromJson(Map<String, dynamic> json) => Person(
        id: _int(json['id']),
        displayName: _str(json['display_name']),
        username: _str(json['username']),
        isOwner: _bool(json['is_owner']),
      );

  final int id;
  final String displayName;
  final String username;
  final bool isOwner;
}

class FolderSummary {
  FolderSummary({
    required this.id,
    required this.name,
    required this.isOwner,
    required this.ownerName,
    required this.recipeCount,
    required this.shared,
    required this.covers,
  });

  factory FolderSummary.fromJson(Map<String, dynamic> json) => FolderSummary(
        id: _int(json['id']),
        name: _str(json['name']),
        isOwner: _bool(json['is_owner']),
        ownerName: _str(json['owner_name']),
        recipeCount: _int(json['recipe_count']),
        shared: _bool(json['shared']),
        covers: (json['covers'] is List) ? (json['covers'] as List).map(_str).toList() : const [],
      );

  final int id;
  final String name;
  final bool isOwner;
  final String ownerName;
  final int recipeCount;
  final bool shared;
  final List<String> covers;
}

class FolderDetail {
  FolderDetail({required this.id, required this.name, required this.role, required this.members, required this.recipes});

  factory FolderDetail.fromJson(Map<String, dynamic> json) => FolderDetail(
        id: _int(json['id']),
        name: _str(json['name']),
        role: _str(json['role']),
        members: _maps(json['members']).map(Person.fromJson).toList(),
        recipes: _maps(json['recipes']).map(RecipeSummary.fromJson).toList(),
      );

  final int id;
  final String name;
  final String role;
  final List<Person> members;
  final List<RecipeSummary> recipes;

  bool get isOwner => role == 'owner';
}

class GroceryListSummary {
  GroceryListSummary({
    required this.id,
    required this.name,
    required this.isOwner,
    required this.ownerName,
    required this.openCount,
    required this.shared,
  });

  factory GroceryListSummary.fromJson(Map<String, dynamic> json) => GroceryListSummary(
        id: _int(json['id']),
        name: _str(json['name']),
        isOwner: _bool(json['is_owner']),
        ownerName: _str(json['owner_name']),
        openCount: _int(json['open_count']),
        shared: _bool(json['shared']),
      );

  final int id;
  final String name;
  final bool isOwner;
  final String ownerName;
  final int openCount;
  final bool shared;
}

class GroceryItem {
  GroceryItem({
    required this.id,
    this.uid = '',
    required this.name,
    required this.amount,
    required this.category,
    required this.checked,
    required this.recipeTitle,
    this.dishes = const [],
  });

  factory GroceryItem.fromJson(Map<String, dynamic> json) => GroceryItem(
        id: _int(json['id']),
        uid: _str(json['uid']),
        name: _str(json['name']),
        amount: _str(json['amount']),
        category: _str(json['category']).isEmpty ? 'Other' : _str(json['category']),
        checked: _bool(json['checked']),
        recipeTitle: _str(json['recipe_title']),
        dishes: json['dishes'] is List ? [for (final place in json['dishes'] as List) _int(place)] : const [],
      );

  final int id;

  /// Which item it is, for good: the server gives the number of a deleted one to the next. Empty from a server before 1.33.
  final String uid;
  final String name;
  final String amount;
  final String category;
  bool checked;
  final String recipeTitle;

  /// Which of the list's dishes need it, by their place in [GroceryListDetail.dishes].
  final List<int> dishes;
}

/// A recipe the list is for.
class GroceryDish {
  const GroceryDish({required this.title, this.id, this.image});

  factory GroceryDish.fromJson(Map<String, dynamic> json) =>
      GroceryDish(id: json['id'] == null ? null : _int(json['id']), title: _str(json['title']), image: json['image'] as String?);

  final int? id;
  final String title;
  final String? image;

  /// The same dish in a newer copy of the list.
  String get key => id == null ? title : '$id';
}

class GroceryListDetail {
  GroceryListDetail({
    required this.id,
    required this.name,
    required this.role,
    required this.version,
    required this.members,
    required this.categories,
    required this.items,
    this.dishes = const [],
  });

  factory GroceryListDetail.fromJson(Map<String, dynamic> json) => GroceryListDetail(
        id: _int(json['id']),
        name: _str(json['name']),
        role: _str(json['role']),
        version: _str(json['version'] ?? json['updated_at']),
        members: _maps(json['members']).map(Person.fromJson).toList(),
        categories: (json['categories'] is List) ? (json['categories'] as List).map(_str).toList() : const [],
        items: _maps(json['items']).map(GroceryItem.fromJson).toList(),
        dishes: _maps(json['dishes']).map(GroceryDish.fromJson).toList(),
      );

  final int id;
  final String name;
  final String role;

  /// Another one whenever anything on the list changed. From a server before 1.34 it's only the time.
  final String version;
  final List<Person> members;
  final List<String> categories;
  final List<GroceryItem> items;

  /// The dishes the list is for, in the order they were added.
  final List<GroceryDish> dishes;

  bool get isOwner => role == 'owner';
}

class PlanEntry {
  PlanEntry({required this.id, required this.day, required this.slot, required this.note, this.recipe, this.ahead = const []});

  factory PlanEntry.fromJson(Map<String, dynamic> json) {
    final recipe = json['recipe'];
    return PlanEntry(
      id: _int(json['id']),
      day: _str(json['day']),
      slot: _str(json['slot']),
      note: _str(json['note']),
      ahead: [for (final line in (json['ahead'] as List? ?? const [])) _str(line)],
      recipe: recipe is Map ? RecipeSummary.fromJson(Map<String, dynamic>.from(recipe)) : null,
    );
  }

  final int id;
  final String day;
  final String slot;
  final String note;
  final RecipeSummary? recipe;

  /// What to do the evening before: soak, marinate, take out of the freezer.
  final List<String> ahead;
}

/// A meal "Plan my week" suggests; nothing is planned yet.
class MealIdea {
  MealIdea({required this.day, required this.slot, required this.why, this.recipe});

  factory MealIdea.fromJson(Map<String, dynamic> json) {
    final recipe = json['recipe'];
    return MealIdea(
      day: _str(json['day']),
      slot: _str(json['slot']),
      why: _str(json['why']),
      recipe: recipe is Map ? RecipeSummary.fromJson(Map<String, dynamic>.from(recipe)) : null,
    );
  }

  final String day;
  final String slot;

  /// "Shares yogurt with Monday", or nothing.
  final String why;
  final RecipeSummary? recipe;
}

class Swap {
  Swap({required this.index, required this.original, required this.replacement, required this.reason});

  factory Swap.fromJson(Map<String, dynamic> json) => Swap(
        index: _int(json['index']),
        original: _str(json['original']),
        replacement: _str(json['replacement']),
        reason: _str(json['reason']),
      );

  final int index;
  final String original;
  final String replacement;
  final String reason;
}

class Member {
  Member({
    required this.id,
    required this.username,
    required this.displayName,
    required this.isAdmin,
    required this.recipeCount,
    required this.isYou,
    this.aiDailyLimit,
    this.aiUsedToday = 0,
    this.storageLimitMb,
    this.storageUsedBytes = 0,
    this.aiSource = 'server',
    this.aiAllowed = true,
  });

  factory Member.fromJson(Map<String, dynamic> json) => Member(
        id: _int(json['id']),
        username: _str(json['username']),
        displayName: _str(json['display_name']),
        isAdmin: _bool(json['is_admin']),
        recipeCount: _int(json['recipe_count']),
        isYou: _bool(json['is_you']),
        aiDailyLimit: _intOrNull(json['ai_daily_limit']),
        aiUsedToday: _int(json['ai_used_today']),
        storageLimitMb: _intOrNull(json['storage_limit_mb']),
        storageUsedBytes: _int(json['storage_used_bytes']),
        aiSource: _str(json['ai_source']) == 'own' ? 'own' : 'server',
        aiAllowed: json['ai_allowed'] != false,
      );

  final int id;
  final String username;
  final String displayName;
  final bool isAdmin;
  final int recipeCount;
  final bool isYou;

  /// AI uses a day this person may have; null is no limit.
  final int? aiDailyLimit;
  final int aiUsedToday;

  /// Room for this person's videos and photos, in MB; null is no limit.
  final int? storageLimitMb;
  final int storageUsedBytes;

  /// 'own' when they use their own AI keys (the admin's daily limit doesn't apply), otherwise 'server'.
  final String aiSource;

  /// Whether the admin lets them use the server's AI (the switch in People).
  final bool aiAllowed;
}

List<T> listOf<T>(dynamic data, T Function(Map<String, dynamic>) build) => _maps(data).map(build).toList();

/// One AI smart import can use (Ollama, Google Gemini, Claude or ChatGPT), as the server shows it:
/// never the key itself, only its last four characters.
class AiProvider {
  AiProvider({
    required this.kind,
    required this.name,
    this.enabled = false,
    this.ready = false,
    this.url = '',
    this.model = '',
    this.models = const [],
    this.hasKey = false,
    this.keyHint = '',
    this.note = '',
  });

  factory AiProvider.fromJson(Map<String, dynamic> json) => AiProvider(
        kind: _str(json['kind']),
        name: _str(json['name']),
        enabled: _bool(json['enabled']),
        ready: _bool(json['ready']),
        url: _str(json['url']),
        model: _str(json['model']),
        models: (json['models'] as List? ?? const []).map(_str).where((m) => m.isNotEmpty).toList(),
        hasKey: _bool(json['has_key']),
        keyHint: _str(json['key_hint']),
        note: _str(json['note']),
      );

  final String kind;
  final String name;
  final bool enabled;
  final bool ready;
  final String url;
  final String model;
  final List<String> models;
  final bool hasKey;
  final String keyHint;
  final String note;

  bool get isOllama => kind == 'ollama';

  /// The settings answer lists the AIs in the order they are tried.
  static List<AiProvider> listFrom(Map data) => (data['ai_providers'] as List? ?? const [])
      .whereType<Map>()
      .map((item) => AiProvider.fromJson(Map<String, dynamic>.from(item)))
      .toList();
}


/// Nutrition per serving, worked out from the ingredients: the AI names and weighs each one,
/// the numbers come from the USDA food table.
class NutritionEstimate {
  NutritionEstimate({
    required this.kcal,
    required this.protein,
    required this.fat,
    required this.carbs,
    this.fiber = 0,
    this.sugar = 0,
    this.sodium = 0,
    this.servings = 1,
    this.dailyPercent = 0,
    this.matched = 0,
    this.total = 0,
    this.items = const [],
    this.source = '',
  });

  factory NutritionEstimate.fromJson(Map<String, dynamic> json) {
    final per = json['per_serving'] is Map ? Map<String, dynamic>.from(json['per_serving'] as Map) : <String, dynamic>{};
    double number(dynamic value) => value is num ? value.toDouble() : double.tryParse('$value') ?? 0;
    return NutritionEstimate(
      kcal: number(per['kcal']),
      protein: number(per['protein']),
      fat: number(per['fat']),
      carbs: number(per['carbs']),
      fiber: number(per['fiber']),
      sugar: number(per['sugar']),
      sodium: number(per['sodium']),
      servings: _intOrNull(json['servings']) ?? 1,
      dailyPercent: _int(json['daily_percent']),
      matched: _int(json['matched']),
      total: _int(json['total']),
      items: _maps(json['items'])
          .map((item) => NutritionItem(_str(item['text']), _str(item['food']), number(item['grams']), number(item['kcal'])))
          .toList(),
      source: _str(json['source']),
    );
  }

  final double kcal;
  final double protein;
  final double fat;
  final double carbs;
  final double fiber;
  final double sugar;
  final double sodium;
  final int servings;
  final int dailyPercent;
  final int matched;
  final int total;
  final List<NutritionItem> items;
  final String source;

  /// The foods that are missing from the numbers although they are a big part of the recipe: then the numbers are too low.
  List<NutritionItem> get leftOut {
    final whole = items.fold(0.0, (sum, item) => sum + item.grams);
    return [for (final item in items) if (item.food.isEmpty && item.grams >= max(1, whole * 0.15)) item];
  }

  /// The numbers for what is being cooked: [factor] times the recipe, shared between [servings]. A recipe that doesn't say how
  /// many it serves ([servings] is null) is for as many as the AI made of it, so every place shows the same number. Per serving stays the same when servings and ingredients grow together; the
  /// whole recipe ([wholeKcal]) grows with them.
  NutritionEstimate forCooking({required double factor, int? servings}) {
    final share = max(1, servings ?? (factor * this.servings).round());
    final by = factor * (this.servings < 1 ? 1 : this.servings) / share;
    if ((by - 1).abs() < 0.0001 && share == this.servings) return this;
    final kcalNow = kcal * by;
    return NutritionEstimate(
      kcal: kcalNow,
      protein: protein * by,
      fat: fat * by,
      carbs: carbs * by,
      fiber: fiber * by,
      sugar: sugar * by,
      sodium: sodium * by,
      servings: share,
      dailyPercent: (kcalNow * 100 / 2000).round(),
      matched: matched,
      total: total,
      items: items,
      source: source,
    );
  }

  /// The same estimate with each ingredient line in other words (its translation).
  NutritionEstimate withWords(Map<String, String> words) => NutritionEstimate(
        kcal: kcal,
        protein: protein,
        fat: fat,
        carbs: carbs,
        fiber: fiber,
        sugar: sugar,
        sodium: sodium,
        servings: servings,
        dailyPercent: dailyPercent,
        matched: matched,
        total: total,
        items: [for (final item in items) NutritionItem(words[item.text] ?? item.text, item.food, item.grams, item.kcal)],
        source: source,
      );

  /// Calories in the whole recipe: every serving together.
  double get wholeKcal => kcal * (servings < 1 ? 1 : servings);

  /// Share of the calories from carbs, protein and fat (4, 4 and 9 kcal per gram), as whole percents.
  (int, int, int) get calorieShares {
    final carbKcal = carbs * 4;
    final proteinKcal = protein * 4;
    final fatKcal = fat * 9;
    final sum = carbKcal + proteinKcal + fatKcal;
    if (sum <= 0) return (0, 0, 0);
    return ((carbKcal * 100 / sum).round(), (proteinKcal * 100 / sum).round(), (fatKcal * 100 / sum).round());
  }
}

/// One ingredient line in the nutrition breakdown: which food it was matched to, its weight and calories.
class NutritionItem {
  NutritionItem(this.text, this.food, this.grams, this.kcal);

  final String text;
  final String food;
  final double grams;
  final double kcal;
}
