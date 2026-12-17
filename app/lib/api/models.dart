/// Data that comes back from the Dishstash server.
library;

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
  User({required this.id, required this.username, required this.displayName, required this.isAdmin});

  factory User.fromJson(Map<String, dynamic> json) => User(
        id: _int(json['id']),
        username: _str(json['username']),
        displayName: _str(json['display_name']),
        isAdmin: _bool(json['is_admin']),
      );

  final int id;
  final String username;
  final String displayName;
  final bool isAdmin;

  Map<String, dynamic> toJson() => {
        'id': id,
        'username': username,
        'display_name': displayName,
        'is_admin': isAdmin,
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
}

class FolderRef {
  FolderRef(this.id, this.name);

  final int id;
  final String name;
}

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
    this.notes = '',
    this.shareToken,
    this.ownerId = 0,
    this.ownerName = '',
    this.canEdit = false,
    this.folders = const [],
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
      notes: _str(json['notes']),
      shareToken: _strOrNull(json['share_token']),
      ownerId: _int(json['owner_id']),
      ownerName: _str(json['owner_name']),
      canEdit: _bool(json['can_edit']),
      folders: _maps(json['folders']).map((f) => FolderRef(_int(f['id']), _str(f['name']))).toList(),
    );
  }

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
  final String notes;
  final String? shareToken;
  final int ownerId;
  final String ownerName;
  final bool canEdit;
  final List<FolderRef> folders;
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
    required this.name,
    required this.amount,
    required this.category,
    required this.checked,
    required this.recipeTitle,
  });

  factory GroceryItem.fromJson(Map<String, dynamic> json) => GroceryItem(
        id: _int(json['id']),
        name: _str(json['name']),
        amount: _str(json['amount']),
        category: _str(json['category']).isEmpty ? 'Other' : _str(json['category']),
        checked: _bool(json['checked']),
        recipeTitle: _str(json['recipe_title']),
      );

  final int id;
  final String name;
  final String amount;
  final String category;
  bool checked;
  final String recipeTitle;
}

class GroceryListDetail {
  GroceryListDetail({
    required this.id,
    required this.name,
    required this.role,
    required this.updatedAt,
    required this.members,
    required this.categories,
    required this.items,
  });

  factory GroceryListDetail.fromJson(Map<String, dynamic> json) => GroceryListDetail(
        id: _int(json['id']),
        name: _str(json['name']),
        role: _str(json['role']),
        updatedAt: _str(json['updated_at']),
        members: _maps(json['members']).map(Person.fromJson).toList(),
        categories: (json['categories'] is List) ? (json['categories'] as List).map(_str).toList() : const [],
        items: _maps(json['items']).map(GroceryItem.fromJson).toList(),
      );

  final int id;
  final String name;
  final String role;
  final String updatedAt;
  final List<Person> members;
  final List<String> categories;
  final List<GroceryItem> items;

  bool get isOwner => role == 'owner';
}

class PlanEntry {
  PlanEntry({required this.id, required this.day, required this.slot, required this.note, this.recipe});

  factory PlanEntry.fromJson(Map<String, dynamic> json) {
    final recipe = json['recipe'];
    return PlanEntry(
      id: _int(json['id']),
      day: _str(json['day']),
      slot: _str(json['slot']),
      note: _str(json['note']),
      recipe: recipe is Map ? RecipeSummary.fromJson(Map<String, dynamic>.from(recipe)) : null,
    );
  }

  final int id;
  final String day;
  final String slot;
  final String note;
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
  Member({required this.id, required this.username, required this.displayName, required this.isAdmin, required this.recipeCount, required this.isYou});

  factory Member.fromJson(Map<String, dynamic> json) => Member(
        id: _int(json['id']),
        username: _str(json['username']),
        displayName: _str(json['display_name']),
        isAdmin: _bool(json['is_admin']),
        recipeCount: _int(json['recipe_count']),
        isYou: _bool(json['is_you']),
      );

  final int id;
  final String username;
  final String displayName;
  final bool isAdmin;
  final int recipeCount;
  final bool isYou;
}

List<T> listOf<T>(dynamic data, T Function(Map<String, dynamic>) build) => _maps(data).map(build).toList();
