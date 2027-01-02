// Draws the app's main screens with sample recipes and saves them as pictures in build/screenshots.
// Not part of the normal test run. Run with: flutter test test/screenshots.dart
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:dishstash/api/models.dart';
import 'package:dishstash/screens/about_screen.dart';
import 'package:dishstash/screens/backups_screen.dart';
import 'package:dishstash/screens/connect_screen.dart';
import 'package:dishstash/screens/cook_screen.dart';
import 'package:dishstash/screens/folders_tab.dart';
import 'package:dishstash/screens/fridge_screen.dart';
import 'package:dishstash/screens/guide_screen.dart';
import 'package:dishstash/screens/home_shell.dart';
import 'package:dishstash/screens/logs_screen.dart';
import 'package:dishstash/screens/my_storage_screen.dart';
import 'package:dishstash/screens/new_password_screen.dart';
import 'package:dishstash/screens/people_screen.dart';
import 'package:dishstash/screens/recipe_screen.dart';
import 'package:dishstash/screens/settings_screen.dart';
import 'package:dishstash/screens/updates_screen.dart';
import 'package:dishstash/screens/usage_screen.dart';
import 'package:dishstash/screens/smart_import_screen.dart';
import 'package:dishstash/screens/storage_screen.dart';
import 'package:dishstash/state/app_state.dart';
import 'package:dishstash/theme.dart';
import 'package:dishstash/util/app_log.dart';
import 'package:dishstash/util/app_update.dart';
import 'package:dishstash/util/cook_timers.dart';
import 'package:dishstash/util/format.dart';
import 'package:dishstash/util/guide.dart';
import 'package:dishstash/util/kept.dart';
import 'package:dishstash/util/network_check.dart';
import 'package:dishstash/util/units.dart';
import 'package:dishstash/screens/whats_new_screen.dart';
import 'package:dishstash/widgets/common.dart';
import 'package:dishstash/widgets/import_jobs.dart';
import 'package:dishstash/widgets/server_update_note.dart';
import 'package:dishstash/widgets/subtitles.dart';
import 'package:dishstash/widgets/update_card.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

const _server = 'https://recipes.example.com';
final _shotKey = GlobalKey();
final Map<String, Uint8List> _pictures = {};

const _recipes = [
  {'id': 9, 'diets': ['high_protein', 'nut_free', 'no_pork_alcohol'], 'category': 'burger', 'title': 'Smoky Beef Burger', 'image': '/images/9.jpg', 'source_kind': 'instagram', 'total_minutes': 35, 'has_video': true},
  {'id': 2, 'diets': ['pescatarian', 'vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'egg_free', 'nut_free', 'no_pork_alcohol'], 'category': 'stew', 'title': 'Chickpea and Potato Curry', 'image': '/images/2.jpg', 'source_kind': 'web', 'total_minutes': 30},
  {'id': 1, 'diets': ['keto', 'low_carb', 'high_protein', 'pescatarian', 'gluten_free', 'egg_free', 'nut_free', 'no_pork_alcohol'], 'category': 'seafood', 'title': 'Creamy Salmon with Spinach', 'image': '/images/1.jpg', 'source_kind': 'instagram', 'total_minutes': 35, 'has_video': true},
  {'id': 3, 'diets': ['pescatarian', 'vegetarian', 'nut_free', 'no_pork_alcohol'], 'category': 'burger', 'title': 'Halloumi Burger with Fries', 'image': '/images/3.jpg', 'source_kind': 'tiktok', 'total_minutes': 30, 'has_video': true},
  {'id': 4, 'diets': ['pescatarian', 'vegetarian', 'vegan', 'low_calorie', 'dairy_free', 'egg_free', 'nut_free', 'no_pork_alcohol'], 'category': 'pasta', 'title': 'Silky Rice Noodles', 'image': '/images/4.jpg', 'source_kind': 'instagram', 'total_minutes': 20},
  {'id': 5, 'diets': ['pescatarian', 'vegetarian', 'dairy_free', 'nut_free', 'no_pork_alcohol'], 'category': 'rice', 'title': 'Korean Bibimbap', 'image': '/images/5.jpg', 'source_kind': 'youtube', 'total_minutes': 30},
  {'id': 6, 'diets': ['pescatarian', 'vegetarian', 'low_calorie', 'mediterranean', 'dairy_free', 'nut_free', 'no_pork_alcohol'], 'category': 'egg', 'title': 'Avocado Toast with Soft Eggs', 'image': '/images/6.jpg', 'source_kind': 'manual', 'total_minutes': 10},
  {'id': 7, 'diets': ['pescatarian', 'vegetarian', 'no_pork_alcohol'], 'category': 'dessert', 'title': 'Chocolate Brownies with Mint', 'image': '/images/7.jpg', 'source_kind': 'web', 'total_minutes': 45},
  {'id': 8, 'diets': ['pescatarian', 'vegetarian', 'gluten_free', 'nut_free', 'no_pork_alcohol'], 'category': 'egg', 'title': 'Hash Browns with Poached Eggs', 'image': '/images/8.jpg', 'source_kind': 'photo', 'total_minutes': 30},
];

/// What the sample server has saved.
List<Map<String, Object>> _library = _recipes;

/// A thousand recipes, in the order of their names.
List<Map<String, Object>> _thousand() {
  final many = [
    for (var i = 0; i < 1000; i++) {..._recipes[i % 9], 'id': i + 1, 'title': '${String.fromCharCode(65 + i * 26 ~/ 1000)}${(_recipes[i % 9]['title']! as String).substring(1)}'},
  ];
  return many;
}

final _detail = {
  'id': 1,
  'title': 'Creamy Salmon with Spinach',
  'description': 'Golden salmon in a garlic cream with spinach, all in one pan.',
  'image': '/images/1.jpg',
  'video': '/videos/1.mp4',
  'step_moments': [{'at': 4.2, 'to': 15}, {'at': 15, 'to': 23.5}, {'at': 31.6, 'to': 44}, null],
  'source_url': 'https://www.instagram.com/p/example/',
  'source_kind': 'instagram',
  'author': 'example.kitchen',
  'servings': 4,
  'yields_text': 'Serves 4',
  'prep_minutes': 15,
  'cook_minutes': 20,
  'total_minutes': 35,
  'ingredients': [
    {'text': '800g salmon fillets, in pieces', 'group': 'In the pan'},
    {'text': '1 large shallot, sliced', 'group': 'In the pan'},
    {'text': '½ cup cream', 'group': 'In the pan'},
    {'text': '200g baby spinach', 'group': 'In the pan'},
    {'text': '2 tbsp lemon juice', 'group': 'In the pan'},
    {'text': '2 tbsp melted butter', 'group': 'To finish'},
    {'text': '1 tsp chilli flakes', 'group': 'To finish'},
  ],
  'steps': [
    {'text': 'Pat the salmon dry and season it with salt, pepper and a little lemon zest.', 'group': null},
    {'text': 'Sear the salmon in a hot pan until golden on both sides, then take it out and soften the shallot.', 'group': null},
    {'text': 'Pour in the cream, add the spinach and the salmon and simmer for 10 to 12 minutes, until the salmon flakes.', 'group': null},
    {'text': 'Spoon over 2 tbsp melted butter, sprinkle with chilli flakes and serve straight from the pan.', 'group': null},
  ],
  'nutrition': <String, String>{},
  'nutrition_estimate': {
    'per_serving': {'kcal': 459, 'protein': 42.1, 'fat': 29.3, 'carbs': 4.9, 'fiber': 1.4, 'sugar': 2.6, 'sodium': 320},
    'servings': 4,
    'daily_percent': 23,
    'matched': 7,
    'total': 7,
    'items': [
      {'text': '800g salmon fillets, in pieces', 'food': 'Fish, salmon, Atlantic, wild, raw', 'grams': 800, 'kcal': 1136},
      {'text': '½ cup cream', 'food': 'Cream, fluid, heavy whipping', 'grams': 120, 'kcal': 408},
    ],
    'source': 'USDA FoodData Central (SR Legacy)',
  },
  'notes': 'Dry the salmon well first, so it turns golden instead of steaming.',
  'share_token': null,
  'owner_id': 1,
  'owner_name': 'Sam',
  'can_edit': true,
  'folders': [
    {'id': 1, 'name': 'Sunday dinners'},
  ],
};

final _persian = {
  'id': 9,
  'title': 'کوبیده مرغ دو رنگ',
  'description': '',
  'image': '/images/9.jpg',
  'video': '/videos/9.mp4',
  'source_url': 'https://www.instagram.com/p/example2/',
  'source_kind': 'instagram',
  'author': 'example.cook',
  'servings': null,
  'yields_text': '',
  'prep_minutes': null,
  'cook_minutes': null,
  'total_minutes': 50,
  'ingredients': [
    {'text': 'سینه مرغ نصف', 'group': 'برای کوبیده مرغ'},
    {'text': 'ران مرغ ۱ عدد', 'group': 'برای کوبیده مرغ'},
    {'text': 'پیاز رنده شده ۱ عدد', 'group': 'برای کوبیده مرغ'},
    {'text': 'جعفری خرد شده ۱ پیمانه', 'group': 'برای کوبیده سبزی'},
    {'text': 'فلفل دلمه ای رنده شده ۱ عدد', 'group': 'برای کوبیده سبزی'},
  ],
  'steps': [
    {'text': 'مرغ را با پیاز رنده شده چرخ کنید.', 'group': null},
  ],
  'nutrition': <String, String>{},
  'notes': '',
  'share_token': null,
  'owner_id': 1,
  'owner_name': 'Sam',
  'can_edit': true,
  'folders': <Map<String, Object>>[],
};

/// A recipe somebody wrote in German, with a video of 60 pictures a second.
final _german = {
  ..._detail,
  'id': 12,
  'language': 'de',
  'title': 'Flammkuchen',
  'description': '',
  'servings': 4,
  'ingredients': [
    {'text': '250 g Mehl', 'group': null},
    {'text': '3 EL Öl', 'group': null},
    {'text': '200 g Crème fraîche', 'group': null},
    {'text': '2 Zwiebeln', 'group': null},
    {'text': '1 TL Salz', 'group': null},
  ],
  'steps': [
    {'text': 'Mehl, Öl und Salz mit 125 ml Wasser verkneten und dünn ausrollen.', 'group': null},
    {'text': 'Mit Crème fraîche bestreichen und die Zwiebeln darauf verteilen.', 'group': null},
  ],
  'notes': '',
  'nutrition_estimate': {
    'per_serving': {'kcal': 61}, 'servings': 4, 'matched': 4, 'total': 5,
    'items': [{'text': '250 g Mehl', 'food': '', 'grams': 250, 'kcal': 0}, {'text': '3 EL Öl', 'food': 'Oil, sunflower', 'grams': 40, 'kcal': 244}],
  },
};
const _flammkuchen = {
  'language': 'en',
  'title': 'Alsatian onion tart',
  'description': '',
  'notes': '',
  'ingredients': [
    {'text': '250 g flour', 'group': null},
    {'text': '3 tbsp oil', 'group': null},
    {'text': '200 g crème fraîche', 'group': null},
    {'text': '2 onions', 'group': null},
    {'text': '1 tsp salt', 'group': null},
  ],
  'steps': [
    {'text': 'Knead the flour, oil and salt with 125 ml of water and roll it out thinly.', 'group': null},
    {'text': 'Spread with crème fraîche and scatter the onions on top.', 'group': null},
  ],
};
bool _toldIt = false;

final _settings = {
  'transcribe': true,
  'whisper_model': 'small',
  'listener': 'server',
  'listener_ready': true,
  'instagram_login': true,
  'tiktok_login': false,
  'facebook_login': false,
  'ai_providers': [
    {'kind': 'gemini', 'name': 'Google Gemini', 'enabled': true, 'ready': true, 'url': '', 'model': 'gemini-3.8-flash',
      'models': ['gemini-3.8-flash', 'gemini-3.6-flash'], 'has_key': true, 'key_hint': '…k3Qa',
      'note': 'Has a free tier. On the free tier Google may use what you send to improve its products.'},
    {'kind': 'ollama', 'name': 'Ollama', 'enabled': true, 'ready': true, 'url': 'http://192.168.1.20:11434', 'model': 'gemma3:4b',
      'models': ['gemma3:4b'], 'has_key': false, 'key_hint': '',
      'note': 'Runs on your own server. Free and private; slower on a small graphics card.'},
    {'kind': 'claude', 'name': 'Claude', 'enabled': false, 'ready': true, 'url': '', 'model': 'claude-haiku-5-5',
      'models': ['claude-haiku-5-5'], 'has_key': true, 'key_hint': '…9f2c',
      'note': 'Paid per use, a fraction of a cent per recipe with Haiku.'},
    {'kind': 'openai', 'name': 'ChatGPT', 'enabled': false, 'ready': false, 'url': '', 'model': '', 'models': <String>[],
      'has_key': false, 'key_hint': '', 'note': 'Paid per use, a fraction of a cent per recipe with GPT-6 Luna.'},
  ],
};

final _serverLog = [
  {'id': 1, 'time': '2026-12-18T03:39:24.000+10:00', 'level': 'info', 'source': 'Server',
    'message': 'Dishstash server 1.38.0 started; data in /data, videos in /videos'},
  {'id': 2, 'time': '2026-12-18T03:44:02.000+10:00', 'level': 'info', 'source': 'Settings', 'message': 'Tested Ollama: working, saved and switched on'},
  {'id': 3, 'time': '2026-12-18T03:52:54.000+10:00', 'level': 'warning', 'source': 'Settings',
    'message': 'Testing Google Gemini failed: Google Gemini answered with an error (400): model not found'},
  {'id': 4, 'time': '2026-12-18T03:54:00.100+10:00', 'level': 'info', 'source': 'Saving', 'task': 'save-b',
    'message': 'Saving a link for Alex\nhttps://www.facebook.com/reel/1234567890'},
  {'id': 5, 'time': '2026-12-18T03:56:51.100+10:00', 'level': 'warning', 'source': 'Saving', 'task': 'save-b', 'result': 'failed',
    'message': "Couldn't save a link for Alex\nThe AI didn't answer, so nothing was saved. Try again in a moment.\nhttps://www.facebook.com/reel/1234567890\nStopped after 171.0 s"},
  {'id': 6, 'time': '2026-12-18T03:57:53.000+10:00', 'level': 'info', 'source': 'Saving', 'task': 'save-a',
    'message': 'Saving a link for Sam\nhttps://www.instagram.com/reel/noodles'},
  {'id': 7, 'time': '2026-12-18T03:57:56.400+10:00', 'level': 'info', 'source': 'Video', 'task': 'save-a', 'message': 'Saved the video from its link: 7.7 MB in 2.9 s\n1080 × 1920, 30 pictures a second, 58 s, 7.7 MB (1.1 Mbit/s), h264 with aac sound'},
  {'id': 8, 'time': '2026-12-18T03:58:10.900+10:00', 'level': 'info', 'source': 'Post', 'task': 'save-a',
    'message': 'Video speech: 1,204 characters, language en\n58 s of video listened to in 14.4 s'},
  {'id': 9, 'time': '2026-12-18T03:58:14.900+10:00', 'level': 'warning', 'source': 'AI', 'task': 'save-a',
    'message': "ChatGPT (gpt-6-luna) didn't answer: ChatGPT is out of quota or busy right now\nreading a recipe · after 4.0 s · asking Ollama next"},
  {'id': 10, 'time': '2026-12-18T03:58:30.100+10:00', 'level': 'info', 'source': 'AI', 'task': 'save-a',
    'message': 'Answered by Ollama (gemma3:4b) in 15.2 s\nreading a recipe'},
  {'id': 11, 'time': '2026-12-18T03:58:31.200+10:00', 'level': 'info', 'source': 'Saving', 'task': 'save-a', 'result': 'saved',
    'message': 'Saved "Garlic noodles" (recipe 24) for Sam\nRead by the AI\nVideo kept: 1080 × 1920, 30 pictures a second, 58 s\n9 ingredients · 6 steps · serves 2\n'
        'Took 38.2 s: downloading the video 2.9 s, listening to it 14.4 s, the AI reading the recipe 19.2 s'},
  {'id': 12, 'time': '2026-12-18T03:59:02.000+10:00', 'level': 'info', 'source': 'Translation', 'task': 'translate-a',
    'message': 'Translating "Flammkuchen" (recipe 12) into English for Sam: 7 lines'},
  {'id': 13, 'time': '2026-12-18T03:59:08.300+10:00', 'level': 'info', 'source': 'Translation', 'task': 'translate-a', 'result': 'done',
    'message': 'Translated "Flammkuchen" (recipe 12) into English for Sam\n"Alsatian onion tart" · 5 ingredients · 2 steps · 6.3 s'},
];

final _folders = [
  {'id': 1, 'name': 'Sunday dinners', 'is_owner': true, 'owner_name': 'Sam', 'recipe_count': 8, 'shared': true, 'covers': ['/images/2.jpg', '/images/5.jpg', '/images/1.jpg', '/images/8.jpg']},
  {'id': 2, 'name': 'Weeknight dinners', 'is_owner': true, 'owner_name': 'Sam', 'recipe_count': 12, 'shared': false, 'covers': ['/images/3.jpg', '/images/4.jpg', '/images/6.jpg', '/images/1.jpg']},
  {'id': 3, 'name': 'Baking', 'is_owner': true, 'owner_name': 'Sam', 'recipe_count': 5, 'shared': false, 'covers': ['/images/7.jpg']},
  {'id': 4, 'name': 'Family favourites', 'is_owner': false, 'owner_name': 'Alex', 'recipe_count': 14, 'shared': true, 'covers': ['/images/5.jpg', '/images/2.jpg', '/images/7.jpg', '/images/3.jpg']},
];

final _list = {
  'id': 1,
  'name': 'Groceries',
  'role': 'owner',
  'version': 'a',
  'members': [
    {'id': 1, 'display_name': 'Sam', 'username': 'sam', 'is_owner': true},
    {'id': 2, 'display_name': 'Alex', 'username': 'alex', 'is_owner': false},
  ],
  'categories': ['Fruit & veg', 'Meat & seafood', 'Dairy & eggs', 'Bakery', 'Pantry', 'Herbs & spices', 'Frozen', 'Drinks', 'Household', 'Other'],
  'dishes': [
    {'id': 1, 'title': 'Creamy Salmon with Spinach', 'image': '/images/1.jpg'},
    {'id': 2, 'title': 'Chickpea and Potato Curry', 'image': '/images/2.jpg'},
    {'id': 9, 'title': 'Smoky Beef Burger', 'image': '/images/9.jpg'},
    {'id': 3, 'title': 'Halloumi Burger with Fries', 'image': '/images/3.jpg'},
    {'id': 8, 'title': 'Hash Browns with Poached Eggs', 'image': '/images/8.jpg'},
    {'id': 4, 'title': 'Silky Rice Noodles', 'image': '/images/4.jpg'},
    {'id': 7, 'title': 'Chocolate Brownies with Mint', 'image': '/images/7.jpg'},
    {'id': 6, 'title': 'Avocado Toast with Soft Eggs', 'image': '/images/6.jpg'},
  ],
  'items': [
    {'id': 1, 'uid': 'item 1', 'name': 'onions', 'amount': '3', 'category': 'Fruit & veg', 'checked': false, 'recipe_title': 'Chickpea and Potato Curry, Smoky Beef Burger', 'dishes': [1, 2]},
    {'id': 2, 'uid': 'item 2', 'name': 'lemons', 'amount': '2', 'category': 'Fruit & veg', 'checked': false, 'recipe_title': 'Creamy Salmon with Spinach', 'dishes': [0]},
    {'id': 3, 'uid': 'item 3', 'name': 'baby spinach', 'amount': '200 g', 'category': 'Fruit & veg', 'checked': false, 'recipe_title': 'Creamy Salmon with Spinach', 'dishes': [0]},
    {'id': 4, 'uid': 'item 4', 'name': 'salmon fillets', 'amount': '800 g', 'category': 'Meat & seafood', 'checked': false, 'recipe_title': 'Creamy Salmon with Spinach', 'dishes': [0]},
    {'id': 5, 'uid': 'item 5', 'name': 'beef mince', 'amount': '600 g', 'category': 'Meat & seafood', 'checked': false, 'recipe_title': 'Smoky Beef Burger', 'dishes': [2]},
    {'id': 6, 'uid': 'item 6', 'name': 'halloumi', 'amount': '250 g', 'category': 'Dairy & eggs', 'checked': false, 'recipe_title': 'Halloumi Burger with Fries', 'dishes': [3]},
    {'id': 7, 'uid': 'item 7', 'name': 'eggs', 'amount': '6', 'category': 'Dairy & eggs', 'checked': false, 'recipe_title': 'Hash Browns with Poached Eggs', 'dishes': [4]},
    {'id': 8, 'uid': 'item 8', 'name': 'rice noodles', 'amount': '400 g', 'category': 'Pantry', 'checked': false, 'recipe_title': 'Silky Rice Noodles', 'dishes': [5]},
    {'id': 9, 'uid': 'item 9', 'name': 'chilli flakes', 'amount': '1 tsp', 'category': 'Herbs & spices', 'checked': false, 'recipe_title': 'Creamy Salmon with Spinach', 'dishes': [0]},
    {'id': 10, 'uid': 'item 10', 'name': 'curry powder', 'amount': '2 tbsp', 'category': 'Herbs & spices', 'checked': false, 'recipe_title': 'Chickpea and Potato Curry', 'dishes': [1]},
    {'id': 11, 'uid': 'item 11', 'name': 'paper towels', 'amount': '', 'category': 'Household', 'checked': false, 'recipe_title': '', 'dishes': <int>[]},
    {'id': 12, 'uid': 'item 12', 'name': 'butter', 'amount': '250 g', 'category': 'Dairy & eggs', 'checked': true, 'recipe_title': 'Chocolate Brownies with Mint', 'dishes': [6]},
    {'id': 13, 'uid': 'item 13', 'name': 'avocados', 'amount': '2', 'category': 'Fruit & veg', 'checked': true, 'recipe_title': 'Avocado Toast with Soft Eggs', 'dishes': [7]},
  ],
};

List<Map<String, dynamic>> _plan() {
  final monday = startOfWeek(DateTime.now());
  String day(int offset) => dayKey(monday.add(Duration(days: offset)));
  Map<String, dynamic> recipe(int index) => {
        ..._recipes[index],
        'serving': index == 8 ? null : {'kcal': 520 + index * 45, 'protein': 24.0 + index * 3, 'carbs': 31.0 + index, 'fat': 18.0 + index},
      };
  return [
    {'id': 1, 'day': day(0), 'slot': 'Dinner', 'note': '', 'recipe': recipe(2)},
    {'id': 2, 'day': day(1), 'slot': 'Lunch', 'note': '', 'recipe': recipe(6)},
    {'id': 3, 'day': day(1), 'slot': 'Dinner', 'note': '', 'recipe': recipe(1), 'ahead': ['Soak the chickpeas in plenty of cold water overnight.']},
    {'id': 4, 'day': day(2), 'slot': 'Dinner', 'note': '', 'recipe': recipe(3)},
    {'id': 5, 'day': day(3), 'slot': 'Breakfast', 'note': '', 'recipe': recipe(8)},
    {'id': 6, 'day': day(3), 'slot': 'Dinner', 'note': '', 'recipe': recipe(0)},
    {'id': 7, 'day': day(4), 'slot': 'Dinner', 'note': 'Eating out', 'recipe': null},
    {'id': 8, 'day': day(5), 'slot': 'Dinner', 'note': '', 'recipe': recipe(5)},
  ];
}

/// What the fake server suggests for a week, and what the app asked it.
Map<String, dynamic> _weekIdeas() {
  final monday = startOfWeek(DateTime.now());
  String day(int offset) => dayKey(DateTime(monday.year, monday.month, monday.day + offset));
  Map<String, dynamic> idea(int offset, int recipe, String why) => {'day': day(offset), 'slot': 'Dinner', 'why': why, 'recipe': _recipes[recipe]};
  return {
    'by_ai': true,
    'notes': ['1 meal is already planned and left as it is.'],
    'ideas': [
      idea(0, 5, 'Shares carrots with Wednesday'),
      idea(1, 3, ''),
      idea(2, 4, 'Shares carrots with Monday'),
      idea(3, 8, 'Shares coriander with Saturday'),
      {'day': day(4), 'slot': 'Dinner', 'why': '', 'recipe': null},
      idea(5, 1, 'Shares coriander with Thursday'),
    ],
  };
}

Map<String, dynamic> _anotherIdea(Map<String, dynamic> ask) => {
      'by_ai': false,
      'notes': <String>[],
      'ideas': [
        {'day': (ask['days'] as List).single, 'slot': 'Dinner', 'why': '', 'recipe': _recipes[6]},
      ],
    };
final _planAsks = <Map<String, dynamic>>[];

/// What is always at home, and what was asked while cooking.
List<String> _pantry = ['Salt', 'Pepper', 'Oil', 'Water'];
final _questions = <Map<String, dynamic>>[];

/// The steps of recipe 9 in its video: nobody looked until the app asks.
bool _looking = false;
const _foundMoments = [{'at': 3.2, 'to': 12}];

/// The recipe was saved the moment before somebody cancelled it.
bool _tooLate = false;

const _busyJob = {
  'id': 'job1',
  'kind': 'url',
  'input': 'https://www.tiktok.com/@cook/video/1',
  'status': 'working',
  'message': '',
  'recipe': null,
};

/// What the fake server says about an import when a test wants it to have ended.
Map<String, dynamic>? _jobNow;

/// What the app asked the fake server to add to a grocery list, so a test can check it arrived.
final _groceryAdds = <Map<String, dynamic>>[];

/// Each AI order the app saved on the fake server.
final _orders = <List<String>>[];

/// People on the fake server, and the limits the app saved for them.
final _people = <Map<String, dynamic>>[
  {'id': 1, 'username': 'sam', 'display_name': 'Sam', 'is_admin': true, 'recipe_count': 42, 'is_you': true,
   'ai_daily_limit': null, 'ai_used_today': 9, 'storage_limit_mb': null, 'storage_used_bytes': 3435973837},
  {'id': 2, 'username': 'alex', 'display_name': 'Alex', 'is_admin': false, 'recipe_count': 17, 'is_you': false,
   'ai_daily_limit': 50, 'ai_used_today': 12, 'storage_limit_mb': 1024, 'storage_used_bytes': 335544320},
  {'id': 3, 'username': 'lina', 'display_name': 'Lina', 'is_admin': false, 'recipe_count': 3, 'is_you': false,
   'ai_daily_limit': null, 'ai_used_today': 0, 'storage_limit_mb': null, 'storage_used_bytes': 0},
];
final _limitsSaved = <String, Map<String, dynamic>>{};

final _usageAsked = <String>[];

Map<String, dynamic> _usage(Map<String, String> asked) {
  final days = int.parse(asked['days'] ?? '30'), everyone = asked['everyone'] == 'true';
  const uses = [3, 0, 5, 8, 2, 4, 11, 6, 7, 1, 0, 9, 5, 3, 12, 6, 4, 2, 8, 10, 5, 3, 7, 0, 4, 6, 9, 2, 5, 12];
  final first = DateTime(2027, 1, 2 - days);
  return {
    'days': [for (var i = 0; i < days; i++) {'day': DateTime(first.year, first.month, first.day + i).toIso8601String().substring(0, 10), 'uses': uses[(i + 90 - days) % 30]}],
    'total': 159, 'before': 121, 'today': 12,
    'what': [
      for (final (kind, label, n) in [('recipe', 'Reading recipes', 61), ('nutrition', 'Nutrition', 38), ('translate', 'Translating recipes', 24), ('aloud', 'Reading steps aloud', 9), ('earlier', 'Before this page was here', 27)])
        {'kind': kind, 'label': label, 'uses': n},
    ],
    'ais': [
      {'name': 'Google Gemini', 'model': 'gemini-3.8-flash', 'own': false, 'answers': 184, 'sent': 402000, 'received': 118000},
      {'name': 'Ollama', 'model': 'gemma3:4b', 'own': false, 'answers': 21, 'sent': 0, 'received': 0},
    ],
    if (everyone) 'people': [{'id': 1, 'name': 'Sam', 'uses': 96}, {'id': 2, 'name': 'Alex', 'uses': 63}, {'id': 3, 'name': 'Lina', 'uses': 0}]
    else ...{'id': int.parse(asked['person'] ?? '1'), 'name': 'Alex', 'source': 'server', 'allowed': true, 'limit': asked['person'] == '2' ? 50 : null, 'left': asked['person'] == '2' ? 38 : null},
  };
}

/// Cloud storage on the fake server, and what the app sent to connect it.
final _storage = <String, dynamic>{
  'provider': 'b2', 'providers': {'b2': 'Backblaze B2', 'r2': 'Cloudflare R2', 's3': 'Other S3 storage'},
  'endpoint': '', 'bucket': '', 'key_id': '', 'secret_hint': '', 'region': '', 'connected': false, 'on': false,
  'limit_gb': 10, 'cloud_bytes': 0, 'cloud_files': 0, 'server_bytes': 3435973837, 'note': '',
  'moving': {'state': 'idle', 'done': 0, 'total': 0, 'message': ''},
  'label': '', 'account': '', 'redirect': '', 'apps': _noApps(),
};
final _storageSent = <Map<String, dynamic>>[];

Map<String, dynamic> _noApps() => {
      for (final (id, name) in [('gdrive', 'Google Drive'), ('dropbox', 'Dropbox'), ('onedrive', 'OneDrive')])
        id: {'name': name, 'ready': false, 'client_id': '', 'secret_hint': ''},
    };

/// A person's own storage on the fake server, the sign-in apps the admin saved and the sign-ins started.
final _myStorage = <String, dynamic>{};
final _appsSaved = <String, Map<String, dynamic>>{};
final _signIns = <Map<String, dynamic>>[];
final _opened = <String>[];

/// Server backups on the fake server.
final _backups = <Map<String, dynamic>>[
  {'name': 'dishstash-2026-12-18-0300-auto.db', 'size': 4404019, 'kind': 'auto', 'on_server': true, 'in_cloud': true, 'when': '2026-12-18 03:00'},
  {'name': 'dishstash-2026-12-17-0300-auto.db', 'size': 4194304, 'kind': 'auto', 'on_server': true, 'in_cloud': true, 'when': '2026-12-17 03:00'},
  {'name': 'dishstash-2026-12-16-0300-auto.db', 'size': 3984588, 'kind': 'auto', 'on_server': false, 'in_cloud': true, 'when': '2026-12-16 03:00'},
];

/// The signed-in person's password was made by the admin; and the passwords the app sent to change it.
bool _mustChange = false;
final _passwordsSent = <Map<String, dynamic>>[];

/// Smart import as someone who isn't the admin sees it, when a test sets it: their own AIs, none set up yet.
Map<String, dynamic>? _memberSettings;

Map<String, dynamic> _memberView() => {
      'ai_allowed': true,
      'ai_source': 'server',
      'server_ai_ready': true,
      'ai_providers': [
        for (final kind in ['ollama', 'gemini', 'claude', 'openai'])
          {
            'kind': kind,
            'name': {'ollama': 'Ollama', 'gemini': 'Google Gemini', 'claude': 'Claude', 'openai': 'ChatGPT'}[kind],
            'enabled': false, 'ready': false, 'url': '', 'model': '', 'models': <String>[], 'has_key': false, 'key_hint': '',
            'note': kind == 'ollama'
                ? "Runs on your own computer. The server has to reach it over the internet, so a home address like 192.168… won't work."
                : 'Paid per use.',
          },
      ],
    };

/// The signed-in person's own marks on recipe 1, as the fake server keeps them.
Map<dynamic, dynamic> _printed = {};
Map<dynamic, dynamic> _target = {};
List<dynamic> _food = [];
final _marks = <String, dynamic>{'cooks': <Object>[], 'category': 'seafood', 'category_from': 'ai', 'diets': ['keto', 'low_carb', 'gluten_free'], 'diets_from': 'rules', 'favourite': false, 'my_note': '', 'cooked': 0, 'last_cooked': null};

const _translated = {
  'language': 'fa',
  'title': 'جوجه کباب',
  'description': 'سیخ‌های مرغ با زعفران و لیمو، کبابی روی آتش و همراه با برنج کره‌ای.',
  'notes': 'سیخ‌های چوبی را ۳۰ دقیقه خیس کنید تا نسوزند.',
  'ingredients': [
    {'text': '۸۰۰ گرم سینه مرغ، نگینی', 'group': 'مواد مزه‌دار کردن'},
    {'text': '۱ عدد پیاز بزرگ، رنده شده', 'group': 'مواد مزه‌دار کردن'},
    {'text': '½ پیمانه ماست یونانی', 'group': 'مواد مزه‌دار کردن'},
    {'text': '¼ قاشق چای‌خوری زعفران ساییده', 'group': 'مواد مزه‌دار کردن'},
    {'text': '۲ قاشق غذاخوری آبلیمو', 'group': 'مواد مزه‌دار کردن'},
    {'text': '۲ قاشق غذاخوری کره آب‌شده', 'group': 'برای پایان کار'},
    {'text': '۱ قاشق چای‌خوری سماق', 'group': 'برای پایان کار'},
  ],
  'steps': [
    {'text': 'پیاز، ماست، آب زعفران و آبلیمو را در کاسه‌ای بزرگ مخلوط کنید.', 'group': null},
    {'text': 'مرغ را اضافه کنید و یک شب در یخچال بگذارید.', 'group': null},
    {'text': 'به سیخ بکشید و ۱۰ تا ۱۲ دقیقه کباب کنید.', 'group': null},
    {'text': 'کره بمالید و سماق بپاشید.', 'group': null},
  ],
};

/// The steps the fake server's AI was asked to read aloud.
final _aloud = <String>[];

/// The fake server can't be reached.
bool _down = false;

/// The subtitles in the fake server's video: not asked for, being made, there.
int _subtitled = 0;

/// Every request the fake server answered, as 'GET /api/lists/1'.
final _asked = <String>[];

http.Client _fakeServer() {
  return MockClient((request) async {
    final path = request.url.path;
    _asked.add('${request.method} $path');
    if (request.url.host == 'nothing.example.com') {
      // what the phone says when a name can't be found
      throw http.ClientException("Failed host lookup: 'nothing.example.com'", request.url);
    }
    if (_down) throw http.ClientException('Connection refused', request.url);
    Object? body;
    if (path == '/api/offline') {
      body = {'recipes': <Object>[]};
    } else if (request.method == 'PUT' && path == '/api/recipes/1/diets') {
      _marks['diets'] = (jsonDecode(request.body) as Map)['diets'];
      _marks['diets_from'] = 'you';
      body = {'diets': _marks['diets'], 'diets_from': 'you'};
    } else if (request.method == 'PUT' && path == '/api/recipes/1/category') {
      _marks['category'] = (jsonDecode(request.body) as Map)['category'];
      _marks['category_from'] = 'you';
      body = {'category': _marks['category'], 'category_from': 'you'};
    } else if (request.method == 'PUT' && path == '/api/recipes/1/mark') {
      final sent = Map<String, dynamic>.from(jsonDecode(request.body) as Map);
      if (sent.containsKey('favourite')) _marks['favourite'] = sent['favourite'];
      if (sent.containsKey('note')) _marks['my_note'] = sent['note'];
      body = _marks;
    } else if (path == '/api/recipes/1/cooked') {
      _marks['cooked'] = (_marks['cooked'] as int) + (request.method == 'POST' ? 1 : -1);
      _marks['last_cooked'] = '2026-12-26T08:00:00Z';
      _marks['cooks'] = [if (_marks['cooked'] != 0) {'id': 7, 'cooked_at': '2026-12-26T08:00:00Z', 'stars': null, 'photo': null}];
      body = _marks;
    } else if (path.startsWith('/api/recipes/1/cooked/7')) {
      final cook = (_marks['cooks'] as List).single as Map<String, Object?>;
      if (request.method == 'PUT') cook['stars'] = (jsonDecode(request.body) as Map)['stars'];
      body = _marks;
    } else if (path == '/api/recipes/1/print') {
      _printed = jsonDecode(request.body) as Map;
      body = {'title': 'Creamy Salmon with Spinach', 'html': '<h1>Creamy Salmon</h1>'};
    } else if (path == '/api/me/food') {
      if (request.method == 'PUT') _food = (jsonDecode(request.body) as Map)['food'] as List;
      body = {'food': _food};
    } else if (path == '/api/me/target') {
      _target = jsonDecode(request.body) as Map;
      body = _target;
    } else if (path == '/api/recipes/1/speech') {
      _aloud.add('${(jsonDecode(request.body) as Map)['text']}');
      return http.Response.bytes([0xFF, 0xFB, 0x90, 0x00], 200, headers: {'content-type': 'audio/mpeg'});
    } else if (path == '/api/recipes/77' || path == '/api/recipes/77/fill') {
      // a video whose recipe the creator sends in a message
      if (path.endsWith('/fill')) _sent = (jsonDecode(request.body) as Map)['text'] as String;
      if (request.method == 'PUT') _sent = '';
      final there = request.method == 'PUT' ? (jsonDecode(request.body) as Map)['ingredients'] as List : [for (final line in _sent.split('\n')) if (line.isNotEmpty) {'text': line, 'group': null}];
      body = {
        ..._recipes[1], 'id': 77, 'title': 'Smoky kebab bowls', 'can_edit': true, 'source_url': 'https://www.instagram.com/p/abc/', 'source_kind': 'instagram',
        'ingredients': there, 'steps': <Object>[], 'notes': '', 'folders': <Object>[],
      };
    } else if (path == '/api/recipes/1/translate') {
      _marks['translations'] = ['fa']; // kept beside the recipe, as the server does
      body = _translated;
    } else if (path == '/api/recipes/cookable') {
      final soon = (jsonDecode(request.body) as Map)['soon'] as List? ?? const [];
      body = {
        'recipes': [
          {..._recipes[4], 'uses_soon': soon, 'have': 4, 'total': 4, 'missing': <String>[], 'missing_indexes': <int>[]},
          {..._recipes[1], 'have': 3, 'total': 5, 'missing': ['potatoes', 'coconut milk'], 'missing_indexes': [2, 6]},
          {..._recipes[5], 'have': 1, 'total': 4, 'missing': ['carrots', 'eggs', 'nori'], 'missing_indexes': [1, 2, 3]},
        ],
      };
    } else if (request.method == 'PUT' && path.startsWith('/api/lists/1/items/')) {
      body = {'ok': true};
    } else if (path == '/api/update') {
      body = {'latest': '', 'soon': ''};
    } else if (path == '/api/health') {
      body = {'app': 'dishstash', 'version': '1.5.0-b2f6aee'};
    } else if (request.method == 'PUT' && path == '/api/settings/ai-order') {
      final order = List<String>.from((jsonDecode(request.body) as Map)['order'] as List);
      _orders.add(order);
      final providers = List<Map>.from(_settings['ai_providers'] as List)
        ..sort((a, b) => order.indexOf('${a['kind']}').compareTo(order.indexOf('${b['kind']}')));
      body = {..._settings, 'ai_providers': providers};
    } else if (request.method == 'PUT' && path == '/api/settings/ai-source') {
      _memberSettings!['ai_source'] = (jsonDecode(request.body) as Map)['source'];
      body = _memberSettings;
    } else if (request.method == 'POST' && path == '/api/storage/test') {
      final sent = Map<String, dynamic>.from(jsonDecode(request.body) as Map);
      _storageSent.add(sent);
      _storage.addAll({
        'provider': sent['provider'], 'endpoint': 'https://${sent['endpoint']}', 'bucket': sent['bucket'],
        'key_id': sent['key_id'], 'secret_hint': '…${(sent['secret'] as String).substring((sent['secret'] as String).length - 4)}',
        'region': 'us-west-004', 'connected': true,
      });
      body = _storage;
    } else if (request.method == 'PUT' && path.startsWith('/api/storage/apps/')) {
      final service = path.split('/').last;
      final sent = Map<String, dynamic>.from(jsonDecode(request.body) as Map);
      _appsSaved[service] = sent;
      (_storage['apps'] as Map)[service] = {
        'name': {'gdrive': 'Google Drive', 'dropbox': 'Dropbox', 'onedrive': 'OneDrive'}[service],
        'ready': true, 'client_id': sent['client_id'], 'secret_hint': '…cret',
      };
      _storage['redirect'] = '${sent['address']}/api/storage/callback';
      body = _storage;
    } else if (request.method == 'POST' && path == '/api/storage/connect') {
      final sent = Map<String, dynamic>.from(jsonDecode(request.body) as Map);
      _signIns.add(sent);
      // as if the person finished signing in in the browser straight away
      if (sent['to'] == 'server') {
        _storage.addAll({'connected': true, 'provider': sent['provider'], 'account': 'sam@example.com', 'label': 'Dropbox (sam@example.com)'});
      } else {
        _myStorage.addAll({
          'connected': true, 'provider': sent['provider'], 'name': 'Dropbox', 'account': 'alex@example.com', 'on': true,
          'files': 3, 'bytes': 52428800, 'usage': {'used': 1288490189, 'total': 2147483648}, 'limit_gb': null, 'note': '',
        });
      }
      body = {'url': 'https://www.dropbox.com/oauth2/authorize?client_id=dbx-key&state=abc'};
    } else if (request.method == 'PUT' && path == '/api/me/storage') {
      final sent = Map<String, dynamic>.from(jsonDecode(request.body) as Map);
      if (sent.containsKey('limit_gb')) _myStorage['limit_gb'] = (sent['limit_gb'] as num) == 0 ? null : sent['limit_gb'];
      if (sent.containsKey('on')) _myStorage['on'] = sent['on'];
      body = _myStorage;
    } else if (path == '/api/me/storage') {
      body = _myStorage;
    } else if (request.method == 'PUT' && path == '/api/storage') {
      final sent = Map<String, dynamic>.from(jsonDecode(request.body) as Map);
      if (sent['on'] == true) {
        // pretend the photos already went up and the cloud is nearly full
        _storage.addAll({'on': true, 'cloud_bytes': 8804682957, 'cloud_files': 212, 'note': 'Cloud storage is 82% full (8.2 GB of 10.0 GB).'});
      }
      body = _storage;
    } else if (path == '/api/storage') {
      body = _storage;
    } else if (request.method == 'POST' && path == '/api/backups') {
      _backups.insert(0, {'name': 'dishstash-2026-12-18-2101-manual.db', 'size': 4404019, 'kind': 'manual',
        'on_server': true, 'in_cloud': true, 'when': '2026-12-18 21:01'});
      body = {'backups': _backups, 'next': '2026-12-19 03:00', 'last': ''};
    } else if (path == '/api/backups') {
      body = {'backups': _backups, 'next': '2026-12-19 03:00', 'last': ''};
    } else if (request.method == 'PUT' && path == '/api/me/password') {
      _passwordsSent.add(Map<String, dynamic>.from(jsonDecode(request.body) as Map));
      _mustChange = false;
      body = {'ok': true};
    } else if (request.method == 'PUT' && path == '/api/me/settings') {
      body = jsonDecode(request.body);
    } else if (path == '/api/users') {
      body = _people;
    } else if (path == '/api/ai-usage') {
      _usageAsked.add(request.url.query);
      body = _usage(request.url.queryParameters);
    } else if (request.method == 'PUT' && path.startsWith('/api/users/') && path.endsWith('/limits')) {
      final id = int.parse(path.split('/')[3]);
      final sent = Map<String, dynamic>.from(jsonDecode(request.body) as Map);
      final person = _people.firstWhere((p) => p['id'] == id);
      _limitsSaved['${person['username']}'] = sent;
      person.addAll(sent);
      body = {'ok': true};
    } else if (request.method == 'POST' && path == '/api/lists/1/recipes') {
      final sent = Map<String, dynamic>.from(jsonDecode(request.body) as Map);
      _groceryAdds.add(sent);
      body = {'added': (sent['indexes'] as List?)?.length ?? 7};
    } else if (path == '/api/recipes') {
      body = _library;
    } else if (path.endsWith('/ask')) {
      _questions.add(jsonDecode(request.body) as Map<String, dynamic>);
      body = {'answer': 'Yes. Use the same amount of thick yogurt, and stir it in with the pan off the heat so it stays smooth. It will taste a little tangier.'};
    } else if (path == '/api/recipes/1/subtitles') {
      final asked = request.method == 'POST' ? (jsonDecode(request.body) as Map)['language'] : request.url.queryParameters['language'];
      if (request.method == 'POST' && asked == 'en') _subtitled = 1;
      final done = asked == 'en' && request.method == 'GET' && _subtitled == 1;
      if (done) _subtitled = 2;
      final silent = asked == 'ja';
      body = {
        'language': asked, 'spoken_in': _subtitled == 0 ? null : 'de', 'ready': [if (_subtitled == 2) 'en', if (_subtitled > 0) 'spoken'],
        'status': silent ? 'failed' : done || (asked == 'en' && _subtitled == 2) ? 'done' : asked == 'en' && _subtitled == 1 ? 'working' : 'idle',
        'message': silent ? 'Nobody speaks in this video, so there are no subtitles.' : '',
        'lines': asked == 'en' && _subtitled == 2
            ? [{'from': 0.5, 'to': 3, 'text': 'Pat the salmon dry, so it turns golden in the pan.'}, {'from': 3.2, 'to': 6, 'text': 'Now the garlic, and only then the cream.'}]
            : null,
      };
    } else if (path == '/api/recipes/9/moments') {
      if (request.method == 'POST') _looking = true;
      final done = _looking && request.method == 'GET';
      body = {'status': done ? 'done' : (_looking ? 'working' : 'idle'), 'message': done ? 'Found 1 of 1 steps in the video.' : '',
        'moments': done ? _foundMoments : null};
    } else if (path == '/api/recipes/9') {
      body = {..._persian, if (_looking) 'step_moments': _foundMoments};
    } else if (path == '/api/recipes/12/translate') {
      _toldIt = true;
      body = _flammkuchen;
    } else if (path == '/api/recipes/12') {
      body = {..._german, 'translations': [if (_toldIt) 'en'], 'told': {if (_toldIt) 'en': _flammkuchen}};
    } else if (path.startsWith('/api/recipes/')) {
      body = {..._detail, ..._marks};
    } else if (request.method == 'POST' && path == '/api/imports') {
      body = _busyJob;
    } else if (path == '/api/imports') {
      body = [_busyJob];
    } else if (request.method == 'DELETE' && path.startsWith('/api/imports/')) {
      body = {'ok': true, 'cancelled': !_tooLate};
    } else if (path.startsWith('/api/imports/')) {
      body = _jobNow ?? _busyJob;
    } else if (path == '/api/folders') {
      body = _folders;
    } else if (path == '/api/lists') {
      body = [
        {'id': 1, 'name': 'Groceries', 'is_owner': true, 'owner_name': 'Sam', 'open_count': 11, 'item_count': 13, 'shared': true},
      ];
    } else if (path.startsWith('/api/lists/')) {
      body = _list;
    } else if (path == '/api/me/pantry') {
      if (request.method == 'PUT') _pantry = [for (final food in (jsonDecode(request.body) as Map)['foods'] as List) '$food'];
      body = {'foods': _pantry};
    } else if (path == '/api/plan/evenings') {
      body = {'evenings': <Object>[]};
    } else if (path == '/api/plan/ideas') {
      final ask = jsonDecode(request.body) as Map<String, dynamic>;
      _planAsks.add(ask);
      body = ask['quick'] == true ? _anotherIdea(ask) : _weekIdeas();
    } else if (path == '/api/plan/many') {
      _planAsks.add(jsonDecode(request.body) as Map<String, dynamic>);
      body = {'ids': [1]};
    } else if (path == '/api/plan') {
      body = {'slots': ['Breakfast', 'Lunch', 'Dinner', 'Snack'], 'start': '', 'days': 7, 'entries': _plan(), 'target': _target};
    } else if (path == '/api/settings') {
      final asked = request.method == 'PUT' ? jsonDecode(request.body) as Map : const <String, dynamic>{};
      body = {...(_memberSettings ?? _settings), if (asked['listener'] != null) 'listener': asked['listener']};
    } else if (path == '/api/logs') {
      final since = int.tryParse(request.url.queryParameters['since'] ?? '0') ?? 0;
      body = {
        'lines': since == 0 ? _serverLog : <Object>[], 'last': 11,
        'about': {'Server': 'Dishstash 1.38.0, up 3 days', 'AIs': 'ChatGPT (gpt-6-luna), Ollama (gemma3:4b)', 'Kept': '42 recipes, 31 videos (1.8 GB)', 'Disk': '212 GB free'},
      };
    } else if (path == '/api/auth/status') {
      body = _memberSettings != null
          ? {'setup_needed': false, 'user': {'id': 2, 'username': 'alex', 'display_name': 'Alex', 'is_admin': false}, 'ai_enabled': false}
          : _mustChange
              ? {'setup_needed': false, 'user': {'id': 3, 'username': 'lina', 'display_name': 'Lina', 'is_admin': false, 'must_change_password': true}, 'ai_enabled': true}
              : {'setup_needed': false, 'user': {'id': 1, 'username': 'sam', 'display_name': 'Sam', 'is_admin': true}, 'ai_enabled': true};
    }
    if (body == null) return http.Response('{"detail":"not found"}', 404);
    return http.Response.bytes(utf8.encode(jsonEncode(body)), 200, headers: {'content-type': 'application/json'});
  });
}

AppState _state({bool saving = true}) {
  final state = AppState()
    ..server = _server
    ..token = 'test'
    ..user = User(id: 1, username: 'sam', displayName: 'Sam', isAdmin: true)
    ..aiEnabled = true
    ..ready = true
    ..httpClient = _fakeServer();
  if (saving) state.jobs = [ImportJob.fromJson(Map<String, dynamic>.from(_busyJob))];
  return state;
}

Future<ByteData> _fileBytes(String path) async => ByteData.sublistView(await File(path).readAsBytes());

/// The Material icons (they ship inside the Flutter SDK) plus the app's own fonts.
Future<void> _loadFonts() async {
  final root = Platform.environment['FLUTTER_ROOT'] ?? '';
  final icons = File('$root/bin/cache/artifacts/material_fonts/MaterialIcons-Regular.otf');
  if (icons.existsSync()) {
    await (FontLoader('MaterialIcons')..addFont(_fileBytes(icons.path))).load();
  }
  const families = {
    'PlusJakartaSans': ['Regular', 'Medium', 'SemiBold', 'Bold', 'ExtraBold'],
    'BricolageGrotesque': ['Bold', 'ExtraBold'],
    'Vazirmatn': ['Regular', 'Medium', 'Bold', 'ExtraBold'],
  };
  for (final entry in families.entries) {
    final loader = FontLoader(entry.key);
    for (final weight in entry.value) {
      loader.addFont(rootBundle.load('assets/fonts/${entry.key}-$weight.ttf'));
    }
    await loader.load();
  }
}

Widget _app(AppState state, Widget home, {ThemeMode mode = ThemeMode.light}) {
  return AppScope(
    state: state,
    child: MaterialApp(
      debugShowCheckedModeBanner: false,
      theme: buildTheme(Brightness.light),
      darkTheme: buildTheme(Brightness.dark),
      themeMode: mode,
      builder: (context, child) => RepaintBoundary(key: _shotKey, child: child),
      home: home,
    ),
  );
}

Future<void> _prepare(WidgetTester tester) async {
  networkChecksOn = false;
  // tests normally draw shadows as hard black outlines; draw them the way the phone does
  debugDisableShadows = false;
  tester.view.physicalSize = const Size(1080, 2400);
  tester.view.devicePixelRatio = 2.625;
  tester.view.padding = const FakeViewPadding(top: 63, bottom: 63);
  tester.view.viewPadding = const FakeViewPadding(top: 63, bottom: 63);
  SharedPreferences.setMockInitialValues({});
  if (_pictures.isEmpty) {
    await tester.runAsync(() async {
      await _loadFonts();
      for (var i = 1; i <= 9; i++) {
        _pictures['$_server/images/$i.jpg'] = File('test/pictures/$i.jpg').readAsBytesSync();
      }
    });
  }
  NetImage.debugImageProvider = (url) => MemoryImage(_pictures[url] ?? _pictures.values.first);
}

Future<void> _settle(WidgetTester tester) async {
  for (var i = 0; i < 6; i++) {
    await tester.pump(const Duration(milliseconds: 120));
  }
  await tester.runAsync(() async {
    for (final element in find.byType(Image).evaluate()) {
      final widget = element.widget as Image;
      await precacheImage(widget.image, element);
    }
  });
  for (var i = 0; i < 4; i++) {
    await tester.pump(const Duration(milliseconds: 120));
  }
}

Future<void> _shoot(WidgetTester tester, String name) async {
  await _settle(tester);
  final boundary = tester.renderObject<RenderRepaintBoundary>(find.byKey(_shotKey));
  await tester.runAsync(() async {
    final image = await boundary.toImage(pixelRatio: tester.view.devicePixelRatio);
    final data = await image.toByteData(format: ui.ImageByteFormat.png);
    final file = File('build/screenshots/$name.png');
    file.parent.createSync(recursive: true);
    file.writeAsBytesSync(data!.buffer.asUint8List());
  });
}

Future<void> _finish(WidgetTester tester, AppState state) async {
  await tester.pumpWidget(const SizedBox());
  await tester.pump(const Duration(seconds: 1));
  state.dispose();
  tester.view.reset();
  debugDisableShadows = true;
}

Finder _tab(String label) => find.byKey(ValueKey('tab-$label'));

/// What was pasted into recipe 77.
String _sent = '';

void main() {
  testWidgets('home, folders, plan and groceries', (tester) async {
    await _prepare(tester);
    final state = _state(saving: false);
    await tester.pumpWidget(_app(state, const HomeShell()));
    await _shoot(tester, '01_recipes');

    await tester.tap(find.byTooltip('Add recipe'));
    await _shoot(tester, '02_add_recipe');
    await tester.tapAt(const Offset(200, 80));
    await _settle(tester);

    await tester.tap(_tab('Folders'));
    await _shoot(tester, '06_folders');
    await tester.tap(_tab('Plan'));
    await _shoot(tester, '07_meal_plan');
    await tester.tap(_tab('Groceries'));
    await _shoot(tester, '08_groceries');
    expect(tester.takeException(), isNull);
    await _finish(tester, state);
  });

  testWidgets('plan my week: choose, look at the ideas, swap one, take one out, put them on the plan', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const HomeShell()));
    await _settle(tester);
    await tester.tap(_tab('Plan'));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('plan-week')));
    await _shoot(tester, '07b_plan_my_week');
    await tester.tap(find.text('30 min'));
    await tester.tap(find.text('More'));
    await _settle(tester);
    await tester.ensureVisible(find.text('Vegetarian'));
    await _settle(tester);
    await tester.tap(find.text('Vegetarian'));
    await _settle(tester);
    await tester.ensureVisible(find.text('Show me ideas'));
    await _settle(tester);
    _planAsks.clear();
    await tester.tap(find.text('Show me ideas'));
    await _settle(tester);
    await tester.drag(find.text('Left open'), const Offset(0, 500)); // the list from its top
    await _shoot(tester, '07c_week_ideas');
    expect(_planAsks.single['slots'], ['Dinner']);
    expect(_planAsks.single['max_minutes'], 30);
    expect(_planAsks.single['diets'], ['vegetarian']);
    expect(find.text('Left open'), findsOneWidget, reason: 'a meal nothing fits is said, not hidden');

    await tester.tap(find.byTooltip('Another idea').first);
    await _settle(tester);
    expect(find.text('Avocado Toast with Soft Eggs'), findsOneWidget);
    expect(_planAsks.last['avoid'], [5], reason: 'the one turned down does not come back');
    expect(_planAsks.last['others'], hasLength(4), reason: 'and none that is already on the screen');
    await tester.tap(find.byTooltip('Take this one out').at(1));
    await _settle(tester);
    await tester.tap(find.text('Put on my plan'));
    await _settle(tester);
    expect(_planAsks.last['meals'], hasLength(4), reason: 'the open one is not planned');
    expect(find.text('4 meals planned.'), findsOneWidget);
    expect(find.text('Put on groceries'), findsOneWidget);
    await _finish(tester, state);
  });

  testWidgets('always at home: tap, type and take off', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const HomeShell()));
    await _settle(tester);
    await tester.tap(_tab('Groceries'));
    await _settle(tester);
    await tester.tap(find.byType(PopupMenuButton<String>).last);
    await _settle(tester);
    await tester.tap(find.text('Always at home'));
    await _settle(tester);
    await tester.tap(find.text('Garlic'));
    await _settle(tester);
    await tester.enterText(find.byKey(const ValueKey('pantry-add')), 'Paprika');
    await tester.testTextInput.receiveAction(TextInputAction.done);
    await _shoot(tester, '08b_always_at_home');
    expect(_pantry, ['Salt', 'Pepper', 'Oil', 'Water', 'Garlic', 'Paprika']);
    await tester.tap(find.byTooltip('Take Oil off'));
    await _settle(tester);
    expect(_pantry, isNot(contains('Oil')));
    await _finish(tester, state);
  });

  testWidgets('groceries: the dishes on top, and only what one of them needs', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const HomeShell()));
    await _settle(tester);
    await tester.tap(_tab('Groceries'));
    await _settle(tester);
    expect(find.text('Shopping for'), findsOneWidget);
    expect(find.text('5 to buy'), findsNothing);
    expect(find.text('4 to buy'), findsOneWidget, reason: 'the salmon: lemons, spinach, fillets and chilli flakes');
    expect(find.textContaining('baby spinach', findRichText: true), findsOneWidget);
    await tester.ensureVisible(find.byKey(const ValueKey('dish-2')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('dish-2')));
    await _shoot(tester, '08c_one_dish');
    expect(find.textContaining('onions', findRichText: true), findsOneWidget);
    expect(find.text('Also for Smoky Beef Burger'), findsOneWidget);
    expect(find.textContaining('baby spinach', findRichText: true), findsNothing);
    await tester.tap(find.byKey(const ValueKey('dish-2')));
    await _settle(tester);
    expect(find.textContaining('baby spinach', findRichText: true), findsOneWidget);
    await _finish(tester, state);
  });

  testWidgets('the evening before: on the plan, and the reminder', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const HomeShell()));
    await _settle(tester);
    await tester.tap(_tab('Plan'));
    await _settle(tester);
    expect(find.textContaining('The evening before: Soak the chickpeas', findRichText: true), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('evening')));
    await _shoot(tester, '07d_evening_before');
    expect(find.text('Remind me'), findsOneWidget);
    await _finish(tester, state);
  });

  testWidgets('ask while you cook: the question goes with the step, the answer stays', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, CookScreen(recipe: Recipe.fromJson(Map<String, dynamic>.from(_detail)), factor: 2)));
    await tester.tap(find.text('Start'));
    await _settle(tester);
    _questions.clear();
    await tester.tap(find.byKey(const ValueKey('ask')));
    await _settle(tester);
    await tester.enterText(find.byKey(const ValueKey('ask-field')), 'Can I use yogurt instead of cream?');
    await tester.testTextInput.receiveAction(TextInputAction.send);
    await _shoot(tester, '05d_ask');
    expect(find.textContaining('same amount of thick yogurt'), findsOneWidget);
    expect(_questions.single['step'], 0);
    expect(_questions.single['servings'], '8 servings');
    expect((_questions.single['steps'] as List).last, contains('4 tbsp melted butter'), reason: 'the amounts being cooked');
    await _finish(tester, state);
  });

  testWidgets('steps in the video: a button on each that is shown, and looking for them in an older recipe', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const RecipeScreen(recipeId: 9)));
    await _settle(tester);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -440));
    await _settle(tester);
    await tester.tap(find.text('Steps'));
    await _settle(tester);
    expect(find.text('Find each step in the video'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const ValueKey('find-moments')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('find-moments')));
    await _settle(tester);
    expect(find.text('See it 0:03'), findsOneWidget);
    expect(find.text('Find each step in the video'), findsNothing);
    await _finish(tester, state);
  });

  testWidgets('a recipe that was sent in a message: pasted into the saved video, and taken back', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const RecipeScreen(recipeId: 77)));
    await _settle(tester);
    Future<void> paste(String text) async {
      expect(find.text('Use screenshots'), findsOneWidget);
      await tester.tap(find.text('Paste what you copied'));
      await _settle(tester);
      await tester.enterText(find.byType(TextField).last, text);
      await tester.tap(find.text('Put it in'));
      await _settle(tester);
    }

    await tester.ensureVisible(find.text('Paste the recipe'));
    await _settle(tester);
    await _shoot(tester, '23_waiting_for_the_recipe');
    await tester.tap(find.text('Paste the recipe'));
    await _settle(tester);
    await paste('500 g beef\n1 onion');
    expect(find.text('Put in 2 ingredients and 0 steps.'), findsOneWidget);
    expect(find.text('Reading the recipe…'), findsNothing);
    expect(find.text('Undo'), findsNothing); // there was nothing before it
    await tester.tap(find.byIcon(Icons.more_vert).first);
    await _settle(tester);
    await tester.tap(find.text('Paste the recipe'));
    await _settle(tester);
    await paste('1 kg lamb');
    expect(find.text('Put in 1 ingredient and 0 steps.'), findsOneWidget);
    await tester.tap(find.text('Undo'));
    await _settle(tester);
    expect(find.textContaining('onion'), findsWidgets);
    expect(find.textContaining('lamb'), findsNothing);
    // the message goes by itself, and with its cross
    for (final cross in [false, true]) {
      await tester.tap(find.byIcon(Icons.more_vert).first);
      await _settle(tester);
      await tester.tap(find.text('Paste the recipe'));
      await _settle(tester);
      await paste('2 kg lamb');
      expect(find.text('Undo'), findsOneWidget);
      if (cross) await tester.tap(find.byIcon(Icons.close).last);
      await tester.pump(Duration(seconds: cross ? 1 : 8));
      await _settle(tester);
      expect(find.text('Undo'), findsNothing);
    }
    await _finish(tester, state);
  });

  testWidgets('a recipe in another language: a switch above its ingredients and steps, and it opens the way it was left', (tester) async {
    await _prepare(tester);
    final state = _state();
    Future<void> open() async {
      await tester.pumpWidget(const SizedBox());
      await tester.pumpWidget(_app(state, const RecipeScreen(recipeId: 12)));
      await _settle(tester);
    }

    await open();
    expect(find.byKey(const ValueKey('language-switch')), findsOneWidget);
    expect(find.text('Deutsch'), findsOneWidget);
    expect(find.text('More'), findsOneWidget, reason: 'all the other languages');
    expect(find.text('61'), findsNothing, reason: 'the flour is missing from it');
    expect(find.text('kcal each'), findsNothing);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -520));
    await _settle(tester);
    expect(find.text('3 EL'), findsOneWidget);
    await tester.ensureVisible(find.text('English'));
    await _settle(tester);
    await tester.tap(find.text('English'));
    await _settle(tester);
    expect(find.text('3 tbsp'), findsOneWidget);
    expect(find.text('flour'), findsOneWidget);
    await _shoot(tester, '04q_language');
    await tester.tap(find.text('Steps'));
    await _settle(tester);
    expect(find.textContaining('Knead the flour'), findsOneWidget);
    // opened again: still in English, and nobody is asked to translate it again
    await open();
    expect(find.text('Alsatian onion tart'), findsOneWidget);
    await tester.ensureVisible(find.text('Deutsch'));
    await _settle(tester);
    await tester.tap(find.text('Deutsch'));
    await _settle(tester);
    expect(find.text('Flammkuchen'), findsOneWidget);
    await open();
    expect(find.text('Flammkuchen'), findsOneWidget);
    expect(_asked.where((asked) => asked == 'POST /api/recipes/12/translate'), hasLength(1));
    // the card says why the number is too low
    await tester.ensureVisible(find.text('Notes'));
    await _settle(tester);
    await tester.tap(find.text('Notes'));
    await _settle(tester);
    expect(find.byKey(const ValueKey('nutrition-too-low')), findsOneWidget);
    await _finish(tester, state);
  });

  testWidgets('subtitles: asked for once, shown in time with the video, and there by themselves the next time', (tester) async {
    await _prepare(tester);
    final state = _state();
    final at = ValueNotifier(const Duration(seconds: 4));
    Future<SubtitleTrack> open() async {
      final track = SubtitleTrack(state.api, 1);
      await tester.pumpWidget(_app(
        state,
        Scaffold(
          backgroundColor: Colors.black,
          body: SafeArea(
            child: ListenableBuilder(
              listenable: Listenable.merge([track, at]),
              builder: (context, _) => Stack(
                children: [
                  Positioned.fill(child: Image(image: MemoryImage(_pictures['$_server/images/1.jpg']!), fit: BoxFit.cover)),
                  if (track.available) Positioned(top: 8, right: 12, child: SubtitleButton(track: track)),
                  Positioned(left: 16, right: 16, bottom: 48, child: SubtitleWords(track: track, position: at.value)),
                ],
              ),
            ),
          ),
        ),
      ));
      unawaited(track.open());
      await _settle(tester);
      return track;
    }

    var track = await open();
    expect(find.text('Subtitles'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('subtitles')));
    await _settle(tester);
    await tester.tap(find.text('English'));
    await _settle(tester);
    expect(find.textContaining('Translating what is said'), findsOneWidget);
    await tester.pump(const Duration(seconds: 3));
    await _settle(tester);
    await _shoot(tester, '04p_subtitles');
    expect(find.text('Now the garlic, and only then the cream.'), findsOneWidget);
    expect(find.text('English'), findsOneWidget, reason: 'the button says which are on');
    at.value = const Duration(milliseconds: 3100);
    await tester.pump();
    expect(find.textContaining('the garlic'), findsNothing, reason: 'nobody says anything now');
    // closed and opened again: they come without asking for them
    track.dispose();
    track = await open();
    at.value = const Duration(seconds: 1);
    await tester.pump();
    expect(find.textContaining('Pat the salmon dry'), findsOneWidget);
    // a language that doesn't work out: off again, and why
    unawaited(track.pick('ja'));
    await _settle(tester);
    expect(track.language, isNull);
    expect(track.message, contains('Nobody speaks'));
    unawaited(track.pick(null));
    await _settle(tester);
    expect(_asked.where((asked) => asked == 'POST /api/recipes/1/subtitles'), hasLength(2));
    await tester.pumpWidget(const SizedBox());
    track.dispose();
    await _finish(tester, state);
  });

  testWidgets('behind another app: the grocery list stops asking the server, and looks again on coming back',
      (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const HomeShell()));
    await _settle(tester);
    await tester.tap(_tab('Groceries'));
    await _settle(tester);
    await tester.pump(const Duration(seconds: 9));
    expect(_asked.where((r) => r.startsWith('GET /api/lists/')), isNotEmpty, reason: 'the list refreshes while shown');

    _asked.clear();
    // the steps Android goes through when another app comes in front
    for (final step in [AppLifecycleState.inactive, AppLifecycleState.hidden, AppLifecycleState.paused]) {
      tester.binding.handleAppLifecycleStateChanged(step);
    }
    await tester.pump(const Duration(seconds: 30));
    expect(_asked.where((r) => r.startsWith('GET /api/lists/')), isEmpty,
        reason: "the phone cuts a background app's internet: nothing is asked then");
    expect(AppLog.lines.any((l) => l.message == 'Dishstash went to the background'), isTrue);

    for (final step in [AppLifecycleState.hidden, AppLifecycleState.inactive, AppLifecycleState.resumed]) {
      tester.binding.handleAppLifecycleStateChanged(step);
    }
    await tester.pump(const Duration(seconds: 1));
    await _settle(tester);
    expect(_asked.where((r) => r.startsWith('GET /api/lists/')), isNotEmpty, reason: 'back in the app: looked at once');
    expect(AppLog.lines.any((l) => l.message == 'Back in Dishstash'), isTrue);
    await _finish(tester, state);
  });

  testWidgets('an import that ends says how in the phone log: saved, saved without its video and why, or failed',
      (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const SizedBox()));
    await state.importLink('https://www.tiktok.com/@cook/video/1');
    _jobNow = {
      ..._busyJob,
      'status': 'done',
      'message': 'Saved without its TikTok video: the download failed: Your IP address is blocked from accessing this post.',
      'recipe': {'id': 7, 'title': 'Garlic noodles'},
    };
    await tester.pump(const Duration(seconds: 3));
    await tester.pump();
    final ended = AppLog.lines.where((l) => l.message.startsWith('Imported "Garlic noodles"')).toList();
    expect(ended, hasLength(1), reason: 'once, however many times the list is looked at');
    expect(ended.single.level, 'warning');
    expect(ended.single.message, contains('Your IP address is blocked from accessing this post'));
    await state.loadJobs();
    expect(AppLog.lines.where((l) => l.message.startsWith('Imported "Garlic noodles"')), hasLength(1));
    _jobNow = null;
    await _finish(tester, state);
  });

  testWidgets('saving can be cancelled, unless it was just saved', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const Scaffold(body: ImportJobsStrip())));
    await state.importLink('https://www.tiktok.com/@cook/video/1');
    await tester.pump();
    expect(find.text('Saving from TikTok video…'), findsOneWidget);
    _tooLate = true;
    await tester.tap(find.text('Cancel'));
    await tester.pump(const Duration(milliseconds: 100));
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.textContaining('too late to cancel'), findsOneWidget);
    expect(state.jobs, hasLength(1));
    _tooLate = false;
    await tester.tap(find.text('Cancel'));
    await tester.pump(const Duration(milliseconds: 100));
    await tester.pump(const Duration(milliseconds: 400));
    expect(state.jobs, isEmpty);
    expect(find.text('Saving from TikTok video…'), findsNothing);
    await _finish(tester, state);
  });

  testWidgets('units: chosen in Settings, shown on the recipe page', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const SettingsScreen()));
    await _settle(tester);
    expect(find.text('As written'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('units')));
    await _shoot(tester, '13_units');
    await tester.tap(find.byKey(const ValueKey('units-us')));
    await _settle(tester);
    expect(state.units, Units.us);
    expect((await SharedPreferences.getInstance()).getString('units'), 'us', reason: 'kept on the phone');
    expect(find.textContaining('US: Ounces and pounds'), findsOneWidget);
    await _finish(tester, state);

    // The same switch sits above the ingredients: one tap changes every amount there and then.
    await _prepare(tester);
    final usState = _state();
    await tester.pumpWidget(_app(usState, const RecipeScreen(recipeId: 1)));
    await _settle(tester);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -440));
    await _settle(tester);
    expect(find.text('800g'), findsOneWidget);
    await tester.tap(find.descendant(of: find.byKey(const ValueKey('units-switch')), matching: find.text('US')));
    await _shoot(tester, '04f_recipe_us');
    expect(usState.units, Units.us);
    expect(find.text('1¾ lb'), findsOneWidget, reason: '800g of salmon in US measures');
    await tester.tap(find.descendant(of: find.byKey(const ValueKey('units-switch')), matching: find.text('As written')));
    await _settle(tester);
    expect(find.text('800g'), findsOneWidget);
    await _finish(tester, usState);
  });

  testWidgets('the steps and the nutrition follow the servings and the units', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const RecipeScreen(recipeId: 1)));
    await _settle(tester);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -440));
    await _settle(tester);
    for (var i = 0; i < 4; i++) {
      // the servings stepper's +, not the ⋮ menu (also called More)
      await tester.tap(find.byIcon(Icons.add_rounded));
      await tester.pump();
    }
    expect(find.text('8 servings'), findsOneWidget);
    await tester.tap(find.text('Steps'));
    await _settle(tester);
    expect(find.textContaining('Spoon over 4 tbsp melted butter'), findsOneWidget, reason: 'twice the servings, twice the butter');

    await tester.tap(find.text('Ingredients'));
    await _settle(tester);
    await tester.tap(find.descendant(of: find.byKey(const ValueKey('units-switch')), matching: find.text('Metric')));
    await _settle(tester);
    await tester.tap(find.text('Steps'));
    await _shoot(tester, '04g_recipe_steps_metric');
    expect(find.textContaining('Spoon over 57 g melted butter'), findsOneWidget, reason: '4 tbsp of butter in grams');

    await tester.tap(find.text('Notes'));
    await _settle(tester);
    expect(find.text('459 kcal'), findsWidgets, reason: 'per serving stays the same: the ingredients doubled too');
    expect(find.textContaining('serves 8'), findsOneWidget);
    expect(find.textContaining('3,672 kcal for all 8'), findsOneWidget);
    await _finish(tester, state);
  });

  testWidgets('recipe page and cooking mode', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const RecipeScreen(recipeId: 1)));
    await _shoot(tester, '03_recipe');
    for (final text in ['459', 'kcal each', '42g', '5g', '29g']) {
      expect(find.text(text), findsOneWidget, reason: 'each number on a tile of its own');
    }
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -440));
    await _shoot(tester, '04_recipe_ingredients');
    await tester.tap(find.text('Steps'));
    await _shoot(tester, '04b_recipe_steps');

    // Picking ingredients turns the bottom bar into one clear button, and tapping it sends just those.
    await tester.tap(find.text('Ingredients'));
    await _settle(tester);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -160));
    await _settle(tester);
    await tester.tap(find.text('salmon fillets, in pieces'));
    await tester.tap(find.text('large shallot, sliced'));
    await _shoot(tester, '04d_recipe_picked');
    expect(find.text('Add 2 to groceries'), findsOneWidget);
    _groceryAdds.clear();
    await tester.tap(find.text('Add 2 to groceries'));
    await _settle(tester);
    expect(_groceryAdds, hasLength(1));
    expect(_groceryAdds.single['recipe_id'], 1);
    expect(_groceryAdds.single['indexes'], [0, 1]);
    expect(find.text('Add 2 to groceries'), findsNothing, reason: 'the picks clear once they are on the list');
    expect(find.text('Start cooking'), findsOneWidget);
    await tester.tap(find.text('Notes'));
    await _shoot(tester, '04e_recipe_nutrition');
    expect(find.text('459 kcal'), findsWidgets);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -420));
    await _shoot(tester, '04n_nutrition');
    await _finish(tester, state);

    await _prepare(tester);
    final persianState = _state();
    await tester.pumpWidget(_app(persianState, const RecipeScreen(recipeId: 9)));
    await _settle(tester);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -300));
    await _settle(tester);
    await _finish(tester, persianState);

    await _prepare(tester);
    final cookState = _state();
    final recipe = Recipe.fromJson(Map<String, dynamic>.from(_detail));
    await tester.pumpWidget(_app(cookState, CookScreen(recipe: recipe, factor: 1)));
    await tester.tap(find.text('Start'));
    for (var i = 0; i < 5; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    await tester.tap(find.text('Next step'));
    for (var i = 0; i < 5; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    await _shoot(tester, '05_cooking_mode');
    await _finish(tester, cookState);
  });

  testWidgets('the first page: each recipe once, and one Filter for the rest', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const HomeShell()));
    await _settle(tester);
    expect(find.byKey(const ValueKey('latest')), findsOneWidget);
    expect(find.text('Smoky Beef Burger'), findsOneWidget, reason: 'the latest is shown large, not again below');
    await tester.tap(find.byKey(const ValueKey('filter')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('choice-video')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('choice-tiktok')));
    await _settle(tester);
    await _shoot(tester, '01d_filter');
    await tester.tap(find.text('Done'));
    await _settle(tester);
    expect(find.text('With video, TikTok'), findsOneWidget, reason: 'the page says what is picked');
    expect(find.text('Halloumi Burger with Fries'), findsOneWidget);
    expect(find.text('Chickpea and Potato Curry'), findsNothing);
    expect(find.byKey(const ValueKey('latest')), findsNothing);
    await tester.tap(find.byKey(const ValueKey('show-all')));
    await _settle(tester);
    expect(find.byKey(const ValueKey('latest')), findsOneWidget);
    // the photo goes while you type, and the keyboard stays
    await tester.tap(find.byType(TextField).first);
    await tester.enterText(find.byType(TextField).first, 'rice');
    await _settle(tester);
    expect(find.byKey(const ValueKey('latest')), findsNothing);
    expect(tester.testTextInput.isVisible, isTrue);
    await _finish(tester, state);
  });

  testWidgets('a thousand recipes: a short first page, and any of them a drag or a tap away', (tester) async {
    await _prepare(tester);
    _library = _thousand();
    addTearDown(() => _library = _recipes);
    final state = _state(saving: false);
    await tester.pumpWidget(_app(state, const HomeShell()));
    await _settle(tester);
    await tester.drag(find.byKey(const ValueKey('latest')), const Offset(0, -900));
    await _shoot(tester, '01b_see_all');
    await tester.tap(find.byKey(const ValueKey('see-all')));
    await _settle(tester);
    expect(find.text('1,000 recipes'), findsOneWidget);
    await _shoot(tester, '01c_all_recipes');

    // hold the handle, half way down: around the letter M
    final handle = await tester.startGesture(tester.getCenter(find.byKey(const ValueKey('quick-scroll'))));
    await handle.moveBy(const Offset(0, 30));
    await tester.pump();
    await handle.moveBy(const Offset(0, 370));
    await tester.pump();
    expect(find.byWidgetPredicate((widget) => widget is Text && widget.data != null && RegExp(r'^[L-P]$').hasMatch(widget.data!)), findsOneWidget);
    await _shoot(tester, '01e_jump');
    await handle.up();
    await _settle(tester);

    await tester.drag(find.byKey(const ValueKey('quick-scroll')), const Offset(0, -900));
    await _settle(tester);
    await tester.ensureVisible(find.byKey(const ValueKey('dish-stew')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('dish-stew')));
    await _settle(tester);
    expect(find.text('111 recipes'), findsOneWidget);
    await _finish(tester, state);
  });

  testWidgets('the Folders tab: own folders, dishes and diets, and moving a recipe that landed in the wrong one', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const HomeShell()));
    await _settle(tester);
    expect(find.byKey(const ValueKey('sorted-burger')), findsNothing, reason: 'not on the Recipes tab');
    await tester.tap(_tab('Folders'));
    await _settle(tester);
    expect(find.text('My folders'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('sorted-burger')));
    await _settle(tester);
    await _shoot(tester, '06b_category');
    expect(find.text('Halloumi Burger with Fries'), findsOneWidget);
    expect(find.text('Chickpea and Potato Curry'), findsNothing);
    await tester.pageBack();
    await _settle(tester);

    // a diet, and a kind of dish within it
    await tester.scrollUntilVisible(find.byKey(const ValueKey('sorted-vegan')), 200,
        scrollable: find.descendant(of: find.byType(FoldersTab), matching: find.byType(Scrollable)).first);
    await _settle(tester);
    await _shoot(tester, '06d_folders_diets');
    await tester.tap(find.byKey(const ValueKey('sorted-vegetarian')));
    await _settle(tester);
    await _shoot(tester, '06c_diet');
    expect(find.text('Creamy Salmon with Spinach'), findsNothing);
    expect(find.byKey(const ValueKey('pill-seafood')), findsNothing, reason: 'no vegetarian fish');
    await tester.ensureVisible(find.byKey(const ValueKey('pill-stew')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('pill-stew')));
    await _settle(tester);
    expect(find.text('Chickpea and Potato Curry'), findsOneWidget);
    expect(find.text('Halloumi Burger with Fries'), findsNothing);
    await tester.pageBack();
    await _settle(tester);
    await _finish(tester, state);

    await _prepare(tester);
    final recipeState = _state();
    await tester.pumpWidget(_app(recipeState, const RecipeScreen(recipeId: 1)));
    await _settle(tester);
    await tester.ensureVisible(find.text('Fish & seafood'));
    await _settle(tester);
    await tester.tap(find.text('Fish & seafood'));
    await _settle(tester);
    await _shoot(tester, '04l_pick_category');
    await tester.tap(find.text('Chicken'));
    await _settle(tester);
    expect(find.text('Fish & seafood'), findsNothing);
    expect(find.text('Chicken'), findsOneWidget);
    await tester.ensureVisible(find.text('Keto'));
    await _settle(tester);
    await tester.tap(find.text('Keto'));
    await _settle(tester);
    await _shoot(tester, '04m_pick_diets');
    await tester.tap(find.text('Low carb').last);
    await tester.tap(find.text('Gluten free').last);
    await tester.pump();
    await tester.tap(find.text('Save'));
    await _settle(tester);
    expect(_marks['diets'], ['keto']);
    expect(find.text('Keto'), findsOneWidget);
    _marks.addAll({
      'category': 'seafood', 'category_from': 'ai', 'diets': ['keto', 'low_carb', 'gluten_free'], 'diets_from': 'rules',
    });
    await _finish(tester, recipeState);
  });

  testWidgets('favourite, own note, cooked it and a translation on the recipe page', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const RecipeScreen(recipeId: 1)));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('favourite')));
    await _settle(tester);
    expect(find.byIcon(Icons.favorite_rounded), findsOneWidget);
    await tester.ensureVisible(find.text('I cooked it'));
    await _settle(tester);
    await tester.tap(find.text('I cooked it'));
    await _settle(tester);
    await tester.tap(find.text('Done'));
    await _settle(tester);
    expect(find.text('Cooked once'), findsOneWidget);

    await tester.ensureVisible(find.text('Any language'));
    await _settle(tester);
    await tester.tap(find.text('Any language'));
    await _settle(tester);
    await tester.tap(find.text('فارسی'));
    await _settle(tester);
    expect(find.text('جوجه کباب'), findsOneWidget);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -300));
    await _settle(tester);

    await tester.ensureVisible(find.text('Notes'));
    await _settle(tester);
    await tester.tap(find.text('Notes'));
    await _settle(tester);
    await tester.ensureVisible(find.byKey(const ValueKey('my-note')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('my-note')));
    await _settle(tester);
    await tester.enterText(find.byType(TextField).last, 'Double the garlic next time.');
    await tester.tap(find.text('Save'));
    await _settle(tester);
    expect(_marks['my_note'], 'Double the garlic next time.');
    // opened again for the picture: as it was written, not translated
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(_app(state, const RecipeScreen(recipeId: 1)));
    await _settle(tester);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -300));
    await _settle(tester);
    await tester.ensureVisible(find.text('Notes'));
    await _settle(tester);
    await tester.tap(find.text('Notes'));
    await _settle(tester);
    await tester.ensureVisible(find.byKey(const ValueKey('my-note')));
    await _settle(tester);
    await _shoot(tester, '04j_my_note');
    _marks
      ..remove('translations')
      ..addAll({'favourite': false, 'my_note': '', 'cooked': 0, 'last_cooked': null, 'cooks': <Object>[]});
    await _finish(tester, state);
  });

  testWidgets("what can I cook: the recipes that use what's at home", (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const FridgeScreen()));
    await _settle(tester);
    await tester.enterText(find.byKey(const ValueKey('at-home')), 'rice noodles, garlic and chickpeas');
    await tester.testTextInput.receiveAction(TextInputAction.done);
    await _settle(tester);
    expect(_food.map((f) => (f as Map)['name']), ['rice noodles', 'garlic', 'chickpeas']);
    expect(find.text('You have everything'), findsOneWidget);
    expect(find.text('Missing 2: potatoes, coconut milk'), findsOneWidget);
    await _shoot(tester, '19_what_can_i_cook');
    _groceryAdds.clear();
    await tester.tap(find.byIcon(Icons.add_shopping_cart_outlined).first);
    await _settle(tester);
    expect(_groceryAdds.single['indexes'], [2, 6]);

    // a food gets the day it goes off, and what uses it says so
    await tester.tap(find.byKey(const ValueKey('food-chickpeas')));
    await _shoot(tester, '19b_when_it_goes_off');
    await tester.tap(find.text('Tomorrow'));
    await _settle(tester);
    expect(find.text('Goes off tomorrow'), findsOneWidget);
    expect(find.text('Uses up the chickpeas'), findsOneWidget);
    await _shoot(tester, '19c_use_it_up');
    await tester.tap(find.byKey(const ValueKey('food-garlic')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('food-gone')));
    await _settle(tester);
    expect(_food, hasLength(2));
    _food = [];
    await _finish(tester, state);
  });

  testWidgets("the week's nutrition: each day, the average, and a target", (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const HomeShell()));
    await tester.tap(_tab('Plan'));
    await _settle(tester);
    expect(find.text('A day on average'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('day-target')));
    await _settle(tester);
    await tester.enterText(find.byKey(const ValueKey('target-kcal')), '1800');
    await tester.enterText(find.byKey(const ValueKey('target-protein')), '110');
    await _shoot(tester, '07f_target');
    await tester.tap(find.text('Save'));
    await _settle(tester);
    expect(_target, {'kcal': 1800, 'protein': 110, 'carbs': null});
    expect(find.text('of 1,800'), findsOneWidget);
    await _shoot(tester, '07e_week_nutrition');
    await tester.drag(find.byType(CustomScrollView).last, const Offset(0, -420));
    await _shoot(tester, '07g_days_nutrition');
    _target = {};
    await _finish(tester, state);
  });

  testWidgets('cooked it: stars, every time it was cooked, and printing what is on the screen', (tester) async {
    await _prepare(tester);
    final calls = <MethodCall>[];
    const channel = MethodChannel('dishstash/native');
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (call) async {
      calls.add(call);
      return call.method == 'printPage' || call.method == 'notificationsOn' ? true : null;
    });
    final state = _state();
    await tester.pumpWidget(_app(state, const RecipeScreen(recipeId: 1)));
    await _settle(tester);
    await tester.ensureVisible(find.text('I cooked it'));
    await _settle(tester);
    await tester.tap(find.text('I cooked it'));
    await _settle(tester);
    expect(find.text('How was it?'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('star-4')));
    await _settle(tester);
    expect(find.text('Very good'), findsOneWidget);
    await _shoot(tester, '04p_stars');
    await tester.tap(find.text('Done'));
    await _settle(tester);
    expect(find.text('Cooked once, 4 ★'), findsOneWidget);
    await tester.ensureVisible(find.text('Notes'));
    await _settle(tester);
    await tester.tap(find.text('Notes'));
    await _settle(tester);
    await tester.ensureVisible(find.text('When you cooked it'));
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -200));
    await _shoot(tester, '04q_when_you_cooked_it');

    await tester.tap(find.byIcon(Icons.more_vert));
    await _settle(tester);
    await tester.tap(find.text('Print or save as PDF'));
    await _settle(tester);
    expect(_printed['servings'], 'Serves 4');
    expect((_printed['steps'] as List), hasLength(4));
    expect((calls.lastWhere((c) => c.method == 'printPage').arguments as Map)['server'], _server);
    _marks.addAll({'cooks': <Object>[], 'cooked': 0, 'last_cooked': null});
    await _finish(tester, state);

    // the steps as a message with buttons, which a watch shows too
    await _prepare(tester);
    final cookState = _state();
    await tester.pumpWidget(_app(cookState, CookScreen(recipe: Recipe.fromJson(Map<String, dynamic>.from(_detail)), factor: 1)));
    await _settle(tester);
    Map<dynamic, dynamic> shown() => calls.lastWhere((c) => c.method == 'cookStep').arguments as Map;
    expect(shown()['next'], 'Start');
    Future<void> press(String what) async {
      await tester.binding.defaultBinaryMessenger.handlePlatformMessage(
          'dishstash/native', const StandardMethodCodec().encodeMethodCall(MethodCall('cookStep', what)), (_) {});
      for (var i = 0; i < 6; i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
    }

    await press('next');
    await press('next');
    await press('next');
    expect([shown()['title'], shown()['next'], shown()['timer']], ['Step 3 of 4', 'Next', 'Start 10 min']);
    await press('next');
    expect([shown()['title'], shown()['next'], shown()['timer']], ['Step 4 of 4', 'Done', '']);
    await tester.pumpWidget(const SizedBox());
    await tester.pump();
    expect(calls.last.method, isNot('cookStep'));
    expect(calls.map((c) => c.method), contains('cookDone'));
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, null);
    await _finish(tester, cookState);
  });

  testWidgets('no connection: recipes and the list stay, a tick waits and is sent later', (tester) async {
    await _prepare(tester);
    var time = DateTime(2026, 12, 27, 12);
    Kept.now = () => time;
    final state = _state();
    await tester.pumpWidget(_app(state, const HomeShell()));
    await _settle(tester);
    await tester.tap(_tab('Groceries'));
    await _settle(tester);
    _down = true;
    time = time.add(const Duration(minutes: 1));
    await tester.pump(const Duration(seconds: 9));
    await _settle(tester);
    expect(find.byKey(const ValueKey('offline-bar')), findsOneWidget);
    _asked.clear();
    await tester.tap(find.byIcon(Icons.radio_button_unchecked).first);
    await _settle(tester);
    expect(state.kept.waiting.value, 1);
    await _shoot(tester, '20_offline_groceries');
    _down = false;
    time = time.add(const Duration(minutes: 1));
    await tester.pump(const Duration(seconds: 9));
    await _settle(tester);
    expect(find.byKey(const ValueKey('offline-bar')), findsNothing);
    expect(state.kept.waiting.value, 0);
    expect(_asked.where((r) => r.startsWith('PUT /api/lists/1/items/')), hasLength(1));
    state.kept.unsure.value = ['milk', 'tea']; // ticks of an older version that don't say which item they were for
    await _settle(tester);
    expect(find.text('Check these on the list: milk, tea.'), findsOneWidget);
    await _shoot(tester, '20_offline_unsure');
    await tester.tap(find.descendant(of: find.byKey(const ValueKey('ticks-unsure')), matching: find.text('OK')));
    await _settle(tester);
    expect(find.byKey(const ValueKey('ticks-unsure')), findsNothing);
    state.kept.unkept.value = true; // the phone is full
    await _settle(tester);
    expect(find.text("Keep the app open until you're back online."), findsOneWidget);
    await _shoot(tester, '20_offline_unkept');
    state.kept.unkept.value = false;
    await _settle(tester);
    expect(find.byKey(const ValueKey('ticks-unkept')), findsNothing);
    Kept.now = DateTime.now;
    await _finish(tester, state);
  });

  testWidgets('cooking: a timer from the step, and hands-free turns the page on "next"', (tester) async {
    await _prepare(tester);
    final calls = <String>[];
    const channel = MethodChannel('dishstash/native');
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (call) async {
      calls.add(call.method == 'speak' ? 'speak ${(call.arguments as Map)['text']}' : call.method);
      return switch (call.method) { 'startTimer' => 'ok', 'mayListen' => true, 'speak' || 'play' => 'done', _ => null };
    });
    var stretch = 0;
    Future<void> hear(String said) async {
      final heard = jsonEncode({'session': ++stretch, 'final': true, 'texts': [said]});
      await tester.binding.defaultBinaryMessenger.handlePlatformMessage(
          'dishstash/native', const StandardMethodCodec().encodeMethodCall(MethodCall('heard', heard)), (_) {});
      for (var i = 0; i < 6; i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
    }

    final state = _state();
    await tester.pumpWidget(_app(state, CookScreen(recipe: Recipe.fromJson(Map<String, dynamic>.from(_detail)), factor: 1)));
    await tester.tap(find.byKey(const ValueKey('hands-free')));
    await tester.pump(const Duration(milliseconds: 100));
    await tester.pump(const Duration(milliseconds: 100));
    expect(calls, containsAllInOrder(['mayListen', 'listen', 'play']));
    expect(_aloud.first, startsWith('Creamy Salmon with Spinach'));
    await hear('next');
    await hear('put the next tray in');
    expect(find.text('Step 1 of 4'), findsOneWidget);
    // a step without a time: "timer" asks how long, and the answer starts it
    await hear('timer');
    expect(find.text('How many minutes? Say a number.'), findsOneWidget);
    expect(_aloud, contains('How many minutes?'));
    await _shoot(tester, '05d_timer_question');
    await hear('ten');
    expect(_aloud.last, '10 minutes, starting now.');
    expect(CookTimers.instance.timers.single.left.inSeconds, closeTo(600, 5));
    await hear('stop the timer');
    expect(CookTimers.instance.timers, isEmpty);
    expect(AppLog.lines.any((l) => l.title == 'Hands-free: heard "ten" → timer for 10 min'), isTrue);
    await hear('next');
    await hear('next step please');
    expect(find.text('Step 3 of 4'), findsOneWidget);
    expect(_aloud.where((t) => t.startsWith('Pour in the cream')), hasLength(1), reason: 'fetched ahead, once');
    expect(calls.where((c) => c.startsWith('speak')), isEmpty, reason: "the AI's voice, not the phone's");
    expect(find.byKey(const ValueKey('set-timer')), findsOneWidget);
    await tester.tap(find.text('Start 10 min'));
    await tester.pump(const Duration(milliseconds: 100));
    expect(calls, contains('startTimer'));
    expect(CookTimers.instance.timers, hasLength(1));
    await _shoot(tester, '05b_cooking_timer');
    await hear('stop');
    expect(calls.last, 'hush');
    await tester.tap(find.text('Stop'));
    await tester.pump(const Duration(milliseconds: 100));
    expect(calls, contains('cancelTimer'));
    expect(CookTimers.instance.timers, isEmpty);
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, null);
    await _finish(tester, state);
  });

  testWidgets('a timer from the Steps tab, and any time on a step that names none', (tester) async {
    await _prepare(tester);
    const channel = MethodChannel('dishstash/native');
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (call) async => call.method == 'startTimer' ? 'ok' : null);
    final state = _state();
    await tester.pumpWidget(_app(state, const RecipeScreen(recipeId: 1)));
    await _settle(tester);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -440));
    await _settle(tester);
    await tester.tap(find.text('Steps'));
    await _settle(tester);
    await tester.ensureVisible(find.text('Start 10 min'));
    await _settle(tester);
    await tester.tap(find.text('Start 10 min'));
    await _shoot(tester, '04k_steps_timer');
    expect(CookTimers.instance.timers.single.label, 'Step 3 · Creamy Salmon with Spinach');
    await CookTimers.instance.cancel(CookTimers.instance.timers.single);
    await _finish(tester, state);

    await _prepare(tester);
    final cookState = _state();
    await tester.pumpWidget(_app(cookState, CookScreen(recipe: Recipe.fromJson(Map<String, dynamic>.from(_detail)), factor: 1)));
    await tester.tap(find.text('Set a timer'));
    await _shoot(tester, '05c_pick_timer');
    await tester.tap(find.text('5 min'));
    await _settle(tester);
    expect(CookTimers.instance.timers, hasLength(1));
    await CookTimers.instance.cancel(CookTimers.instance.timers.single);
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, null);
    await _finish(tester, cookState);
  });

  testWidgets('smart import: who listens to videos', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const SmartImportScreen()));
    await _settle(tester);
    await tester.scrollUntilVisible(find.byKey(const ValueKey('listener')), 300, scrollable: find.byType(Scrollable).first);
    await _settle(tester);
    expect(find.text('Most accurate', skipOffstage: false), findsOneWidget);
    await tester.ensureVisible(find.text('My server'));
    await tester.tap(find.text('AI'));
    await _settle(tester);
    expect(find.textContaining("Google Gemini writes down what's said"), findsOneWidget);
    expect(find.text('Most accurate', skipOffstage: false), findsNothing, reason: "that's about the server's own listening");
    await _shoot(tester, '11e_smart_import_listening');
    await _finish(tester, state);
  });

  testWidgets('smart import: one card per AI, dragged into a new order', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const SmartImportScreen()));
    await _shoot(tester, '11_smart_import');
    expect(find.text('On · asked first'), findsOneWidget);
    expect(find.text('On · asked if the ones above fail'), findsOneWidget);
    expect(find.text('Key saved …9f2c', skipOffstage: false), findsOneWidget);

    // Dragging Ollama's handle above Gemini puts Ollama first, and the new order is saved on the server.
    Finder card(String kind) => find.byKey(ValueKey('ai-$kind'));
    expect(tester.getTopLeft(card('gemini')).dy, lessThan(tester.getTopLeft(card('ollama')).dy));
    _orders.clear();
    final start = tester.getCenter(find.byKey(const ValueKey('drag-ollama')));
    final target = tester.getTopLeft(card('gemini')).dy - 10;
    final gesture = await tester.startGesture(start);
    await tester.pump(const Duration(milliseconds: 50));
    for (var step = 1; step <= 10; step++) {
      await gesture.moveTo(Offset(start.dx, start.dy + (target - start.dy) * step / 10));
      await tester.pump(const Duration(milliseconds: 30));
    }
    await gesture.up();
    await _settle(tester);
    expect(_orders, [
      ['ollama', 'gemini', 'claude', 'openai'],
    ]);
    expect(tester.getTopLeft(card('ollama')).dy, lessThan(tester.getTopLeft(card('gemini')).dy));
    expect(find.text('On · asked first'), findsOneWidget);
    await _shoot(tester, '11b_smart_import_reordered');
    await _finish(tester, state);
  });

  testWidgets("smart import for someone else: the server's AI, or their own keys", (tester) async {
    await _prepare(tester);
    _memberSettings = _memberView();
    final state = _state()..user = User(id: 2, username: 'alex', displayName: 'Alex', isAdmin: false);
    await tester.pumpWidget(_app(state, const SmartImportScreen()));
    await _shoot(tester, '11c_smart_import_member');
    expect(find.textContaining('read by the AI the admin set up'), findsOneWidget);
    expect(find.byKey(const ValueKey('ai-gemini')), findsNothing);
    expect(find.text('Read videos'), findsNothing, reason: 'listening and sign-ins are the admin\'s');
    await tester.tap(find.text('My own keys'));
    await _settle(tester);
    expect(_memberSettings!['ai_source'], 'own');
    expect(find.byKey(const ValueKey('ai-ollama')), findsOneWidget);
    expect(find.textContaining('you pay your AI yourself'), findsOneWidget);
    await _shoot(tester, '11d_smart_import_own_keys');
    _memberSettings = null;
    await _finish(tester, state);
  });

  testWidgets('storage: connect Backblaze, keep new files in the cloud, see the warning', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const StorageScreen()));
    await _shoot(tester, '14_storage');
    expect(find.text('On this server: 3.2 GB'), findsOneWidget);

    Future<void> reveal(String key) async {
      await tester.scrollUntilVisible(find.byKey(ValueKey(key)), 120, scrollable: find.byType(Scrollable).first);
      await tester.pump();
    }

    await reveal('cloud-connect');
    await tester.tap(find.byKey(const ValueKey('cloud-connect')));
    await _settle(tester);
    expect(find.text('Fill in the address, the bucket and the key ID.'), findsOneWidget);
    await tester.drag(find.byType(Scrollable).first, const Offset(0, 3000)); // back to the top
    await _settle(tester);
    for (final (key, text) in [
      ('cloud-endpoint', 's3.us-west-004.backblazeb2.com'),
      ('cloud-bucket', 'dishstash-photos'),
      ('cloud-key-id', '004a1b2c3d'),
      ('cloud-secret', 'K004secretWXYZ'),
    ]) {
      await reveal(key);
      await tester.enterText(find.byKey(ValueKey(key)), text);
    }
    await reveal('cloud-connect');
    await tester.tap(find.byKey(const ValueKey('cloud-connect')));
    await _settle(tester);
    expect(_storageSent.single, {
      'provider': 'b2', 'endpoint': 's3.us-west-004.backblazeb2.com', 'bucket': 'dishstash-photos',
      'key_id': '004a1b2c3d', 'secret': 'K004secretWXYZ', 'region': '',
    });
    expect(find.textContaining('Backblaze B2  ·  dishstash-photos'), findsOneWidget);

    // the page is longer now (Sign-in apps below): bring the switch into view, then go back to the top to read
    await tester.ensureVisible(find.byKey(const ValueKey('cloud-on')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('cloud-on')));
    await _settle(tester);
    await tester.drag(find.byType(Scrollable).first, const Offset(0, 3000));
    await _settle(tester);
    expect(find.text('In the cloud: 8.2 GB of 10 GB  ·  212 files'), findsOneWidget);
    expect(find.text('Cloud storage is 82% full (8.2 GB of 10.0 GB).'), findsOneWidget);
    await _shoot(tester, '14b_storage_connected');
    await _finish(tester, state);
  });

  testWidgets('storage: Google Drive, Dropbox and OneDrive, for the server and for each person', (tester) async {
    await _prepare(tester);
    const native = MethodChannel('dishstash/native');
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(native, (call) async {
      if (call.method == 'openUrl') {
        _opened.add((call.arguments as Map)['url'] as String);
        return true;
      }
      return null;
    });
    _storage.addAll({'connected': false, 'on': false, 'provider': 'b2', 'cloud_files': 0, 'cloud_bytes': 0, 'note': '',
      'label': '', 'account': '', 'apps': _noApps()});
    final state = _state();
    await tester.pumpWidget(_app(state, const StorageScreen()));
    await _settle(tester);

    // the admin sets up Dropbox's sign-in app once, with the steps and the address to come back to
    await tester.scrollUntilVisible(find.byKey(const ValueKey('cloud-app-dropbox')), 200, scrollable: find.byType(Scrollable).first);
    await tester.tap(find.byKey(const ValueKey('cloud-app-dropbox')));
    await _settle(tester);
    expect(find.textContaining('https://recipes.example.com/api/storage/callback'), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('cloud-app-id')), 'dbx-key');
    await tester.enterText(find.byKey(const ValueKey('cloud-app-secret')), 'dbx-secret');
    await _shoot(tester, '14c_storage_sign_in_app');
    await tester.ensureVisible(find.byKey(const ValueKey('cloud-app-save')));
    await tester.tap(find.byKey(const ValueKey('cloud-app-save')));
    await _settle(tester);
    expect(_appsSaved['dropbox'], {'client_id': 'dbx-key', 'client_secret': 'dbx-secret', 'address': _server});
    expect(find.descendant(of: find.byKey(const ValueKey('cloud-app-dropbox')), matching: find.text('Set up')), findsOneWidget);

    // Google Drive isn't set up yet: it says so; Dropbox connects by signing in in the browser
    await tester.drag(find.byType(Scrollable).first, const Offset(0, 3000));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('cloud-choice-gdrive')));
    await _settle(tester);
    expect(find.textContaining("Google Drive needs this server's own sign-in app first"), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('cloud-choice-dropbox')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('cloud-sign-in')));
    await _settle(tester);
    expect(_signIns.last, {'provider': 'dropbox', 'to': 'server'});
    expect(_opened.last, startsWith('https://www.dropbox.com/oauth2/authorize'));
    expect(find.textContaining('Finish signing in to Dropbox'), findsOneWidget);
    await tester.pump(const Duration(seconds: 3)); // the screen checks again while waiting
    await _settle(tester);
    expect(find.text('Dropbox (sam@example.com)'), findsOneWidget);
    await _finish(tester, state);

    // each person connects their own, from Settings → My storage
    await _prepare(tester);
    _myStorage
      ..clear()
      ..addAll({'connected': false, 'provider': '', 'name': '', 'account': '', 'on': false, 'files': 0, 'bytes': 0,
        'usage': null, 'available': [{'id': 'dropbox', 'name': 'Dropbox'}, {'id': 'gdrive', 'name': 'Google Drive'}],
        'server_cloud': 'Dropbox (sam@example.com)', 'moving': {'state': 'idle', 'done': 0, 'total': 0, 'message': ''}});
    final member = _state()..user = User(id: 2, username: 'alex', displayName: 'Alex', isAdmin: false);
    await tester.pumpWidget(_app(member, const MyStorageScreen()));
    await _shoot(tester, '14d_my_storage');
    expect(find.text("Now: in the server's cloud storage (Dropbox (sam@example.com))."), findsOneWidget);
    expect(find.text('Connect Google Drive'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('connect-dropbox')));
    await _settle(tester);
    expect(_signIns.last, {'provider': 'dropbox', 'to': 'me'});
    await tester.pump(const Duration(seconds: 3));
    await _settle(tester);
    expect(find.byKey(const ValueKey('my-storage-name')), findsOneWidget);
    expect(find.text('Your videos and photos there: 50 MB  ·  3 files'), findsOneWidget);
    expect(find.text('Limit: none'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('my-storage-limit')));
    await _settle(tester);
    await tester.enterText(find.byType(TextField).last, '5');
    await tester.tap(find.text('Save'));
    await _settle(tester);
    expect(find.text('Limit: 5 GB'), findsOneWidget, reason: 'a limit of their own');
    await _shoot(tester, '14e_my_storage_connected');
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(native, null);
    await _finish(tester, member);
  });

  testWidgets('a password the admin made: choose your own before anything else', (tester) async {
    await _prepare(tester);
    _mustChange = true;
    final state = _state()..user = User(id: 3, username: 'lina', displayName: 'Lina', isAdmin: false, mustChangePassword: true);
    await tester.pumpWidget(_app(state, const NewPasswordScreen()));
    await _shoot(tester, '15_new_password');
    await tester.enterText(find.byKey(const ValueKey('given-password')), 'given-pass-1');
    await tester.enterText(find.byKey(const ValueKey('new-password')), 'my-own-pass');
    await tester.enterText(find.byKey(const ValueKey('new-password-again')), 'my-own-pas');
    await tester.tap(find.byKey(const ValueKey('save-password')));
    await _settle(tester);
    expect(find.text("The two new passwords aren't the same."), findsOneWidget);
    expect(_passwordsSent, isEmpty);
    await tester.enterText(find.byKey(const ValueKey('new-password-again')), 'my-own-pass');
    await tester.tap(find.byKey(const ValueKey('save-password')));
    await _settle(tester);
    expect(_passwordsSent.single, {'current_password': 'given-pass-1', 'new_password': 'my-own-pass'});
    expect(state.user!.mustChangePassword, false, reason: 'the server cleared it, and the app moves on');
    await _finish(tester, state);
  });

  testWidgets('backups: nightly copies, back up now', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const BackupsScreen()));
    await _shoot(tester, '16_backups');
    expect(find.text('2026-12-18 03:00  ·  Nightly'), findsOneWidget);
    expect(find.text('4 MB  ·  in cloud storage'), findsOneWidget); // only in the cloud: the server's disk lost it
    expect(find.textContaining('in cloud storage'), findsWidgets);
    await tester.tap(find.byKey(const ValueKey('back-up-now')));
    await _settle(tester);
    expect(find.text('2026-12-18 21:01  ·  Made with Back up now'), findsOneWidget);
    await _finish(tester, state);
  });

  testWidgets('connect: test a server address before connecting', (tester) async {
    await _prepare(tester);
    final state = AppState()
      ..ready = true
      ..httpClient = _fakeServer();
    await tester.pumpWidget(_app(state, const ConnectScreen()));
    await _settle(tester);

    await tester.enterText(find.byType(TextField), 'nothing.example.com');
    await tester.tap(find.byKey(const ValueKey('test-server')));
    await _settle(tester);
    expect(find.text("Can't find nothing.example.com. Check the spelling, and that this phone is online."), findsOneWidget);

    await tester.enterText(find.byType(TextField), 'recipes.example.com');
    await tester.pump();
    expect(find.textContaining("Can't find"), findsNothing, reason: 'a new address clears the old result');
    await tester.tap(find.byKey(const ValueKey('test-server')));
    await _shoot(tester, '00_connect_test');
    expect(find.text('Dishstash 1.5.0 found at https://recipes.example.com'), findsOneWidget);
    expect(state.server, isNull, reason: "testing an address doesn't connect to it");
    expect(find.byKey(const ValueKey('unencrypted')), findsNothing);

    // plain http only on the home network, with a warning; never to an address on the internet
    await tester.enterText(find.byType(TextField), 'http://203.0.113.5:8484');
    await tester.tap(find.byKey(const ValueKey('test-server')));
    await _settle(tester);
    expect(find.textContaining('Use https:// for an address on the internet'), findsOneWidget);
    await tester.enterText(find.byType(TextField), '192.168.1.20:8484');
    await tester.tap(find.byKey(const ValueKey('test-server')));
    await _settle(tester);
    expect(find.text('Dishstash 1.5.0 found at http://192.168.1.20:8484'), findsOneWidget);
    expect(find.byKey(const ValueKey('unencrypted')), findsOneWidget);
    await _finish(tester, state);
  });

  testWidgets('logs: the server log, newest first', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const LogsScreen()));
    await _shoot(tester, '12_logs');
    expect(find.textContaining('9 ingredients · 6 steps'), findsOneWidget, reason: 'details under the line');
    expect(find.textContaining('212 GB free'), findsNothing);
    await tester.tap(find.byKey(const ValueKey('log-about')));
    await _settle(tester);
    expect(find.textContaining('212 GB free'), findsOneWidget, reason: 'what the server is, above its log');
    await tester.tap(find.byKey(const ValueKey('log-about')));
    await _settle(tester);
    // saving a recipe is one entry; its steps are a tap away
    expect(find.text('Not saved'), findsOneWidget);
    expect(find.textContaining('Answered by Ollama'), findsNothing);
    await tester.tap(find.text('5 steps'));
    await _settle(tester);
    await _shoot(tester, '12_logs_steps');
    expect(find.textContaining('Answered by Ollama'), findsOneWidget);
    expect(find.text('+37.1 s'), findsOneWidget);
    await tester.tap(find.text('5 steps'));
    await _settle(tester);
    await tester.enterText(find.byKey(const ValueKey('log-search')), 'gemini');
    await _settle(tester);
    expect(find.textContaining('Testing Google Gemini failed'), findsOneWidget);
    expect(find.textContaining('Garlic noodles'), findsNothing);
    await tester.enterText(find.byKey(const ValueKey('log-search')), '');
    await _settle(tester);
    await tester.tap(find.text('Problems'));
    await _settle(tester);
    expect(find.textContaining('Tested Ollama'), findsNothing);
    expect(find.textContaining('Garlic noodles'), findsNothing, reason: 'saved, whatever happened on the way');
    expect(find.text('Not saved'), findsOneWidget);
    await _finish(tester, state);
  });

  testWidgets('people: usage shown, limits set per person', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const PeopleScreen()));
    await _shoot(tester, '13_people');
    expect(find.textContaining('12 of 50 AI today  ·  320 MB of 1 GB'), findsOneWidget);
    expect(find.textContaining('9 AI today  ·  3.2 GB'), findsOneWidget, reason: 'the admin has no limits');
    expect(find.textContaining('0 AI today  ·  0 MB'), findsOneWidget);

    // Lina: 20 AI uses a day and half a gigabyte.
    await tester.tap(find.byKey(const ValueKey('menu-lina')));
    await _settle(tester);
    await tester.tap(find.text('Set limits'));
    await _settle(tester);
    await tester.enterText(find.byKey(const ValueKey('limit-ai')), 'lots');
    await tester.tap(find.byKey(const ValueKey('save-limits')));
    await _settle(tester);
    expect(find.text('Type a whole number, or leave it empty for no limit'), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('limit-ai')), '20');
    await tester.enterText(find.byKey(const ValueKey('limit-storage')), '0.5');
    await _shoot(tester, '13b_people_limits');
    await tester.tap(find.byKey(const ValueKey('save-limits')));
    await _settle(tester);
    expect(_limitsSaved['lina'], {'ai_daily_limit': 20, 'storage_limit_mb': 512, 'ai_allowed': true});
    expect(find.textContaining('0 of 20 AI today  ·  0 MB of 512 MB'), findsOneWidget);

    // Alex's sheet opens with his limits filled in; "No limits" takes them off.
    await tester.tap(find.byKey(const ValueKey('person-alex')));
    await _settle(tester);
    expect(find.widgetWithText(TextField, '50'), findsOneWidget);
    expect(find.widgetWithText(TextField, '1'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('no-limits')));
    await _settle(tester);
    expect(_limitsSaved['alex'], {'ai_daily_limit': null, 'storage_limit_mb': null, 'ai_allowed': true});
    expect(find.textContaining('12 AI today  ·  320 MB'), findsOneWidget);

    // Lina: turn the server's AI off for her only.
    await tester.tap(find.byKey(const ValueKey('person-lina')));
    await _settle(tester);
    await tester.tap(find.byKey(const ValueKey('limit-ai-allowed')));
    await _settle(tester);
    expect(find.textContaining('Off: their recipes are read without AI'), findsOneWidget);
    await _shoot(tester, '13c_people_ai_off');
    await tester.ensureVisible(find.byKey(const ValueKey('save-limits')));
    await tester.tap(find.byKey(const ValueKey('save-limits')));
    await _settle(tester);
    expect(_limitsSaved['lina']!['ai_allowed'], false);
    expect(find.textContaining('Your AI off'), findsOneWidget);
    await _finish(tester, state);
  });

  testWidgets("about: who made it, both versions, and what's new", (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const SettingsScreen()));
    await _settle(tester);
    final about = find.byKey(const ValueKey('about'));
    await tester.scrollUntilVisible(about, 300);
    // the last row: brought all the way into view, clear of the phone's bottom edge, before it's tapped
    await tester.ensureVisible(about);
    await _settle(tester);
    await tester.tap(about);
    await _shoot(tester, '17_about');
    expect(find.text('Made by $developerName'), findsOneWidget);
    await tester.scrollUntilVisible(find.textContaining('Server 1.5.0'), 200, scrollable: find.byType(Scrollable).last);
    expect(find.textContaining('Server 1.5.0'), findsOneWidget, reason: "the server's version from /api/health");
    await tester.scrollUntilVisible(find.byKey(const ValueKey('whats-new')), -200, scrollable: find.byType(Scrollable).last);
    await _settle(tester);

    await tester.tap(find.byKey(const ValueKey('whats-new')));
    await _shoot(tester, '18_whats_new');
    final version = RegExp(r'^version:\s*([^+\s]+)', multiLine: true).firstMatch(File('pubspec.yaml').readAsStringSync())!.group(1);
    expect(find.byKey(ValueKey('version-$version')), findsOneWidget, reason: 'the newest version comes first');
    expect(find.byType(Card), findsWidgets, reason: 'one card per version');
    await _finish(tester, state);
  });

  testWidgets('an update: the card, asking to be allowed, downloading, and putting it away', (tester) async {
    await _prepare(tester);
    final state = _state();
    const native = MethodChannel('dishstash/native');
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(native, (call) async => call.method == 'mayInstall' ? false : null);
    final update = AppUpdate(current: '1.40.0');
    await tester.pumpWidget(_app(state, Scaffold(body: SafeArea(child: Column(children: [UpdateCard(update: update), const ServerUpdateNote()])))));
    await _settle(tester);
    expect(find.byKey(const ValueKey('update-card')), findsNothing);
    await update.serverHas('1.41.0-5befcb6');
    state
      ..serverUpdate = '1.42.0'
      ..notifyListeners();
    await _settle(tester);
    expect(find.text('Dishstash 1.41.0 is ready'), findsOneWidget);
    expect(find.text('Server update available: 1.42.0'), findsOneWidget);
    await _shoot(tester, '19_update');
    await tester.tap(find.byKey(const ValueKey('update-now')));
    await _settle(tester);
    expect(find.text('Open that page'), findsOneWidget, reason: 'the phone has to allow it first');
    update
      ..step = UpdateStep.loading
      ..progress = 0.4
      ..notifyListeners();
    await tester.pump();
    expect(find.text('Downloading… 40%'), findsOneWidget);
    update
      ..step = UpdateStep.ready
      ..notifyListeners();
    await tester.pump();
    await tester.tap(find.text('Not now'));
    await _settle(tester);
    expect(find.byKey(const ValueKey('update-card')), findsNothing);
    await update.serverHas('1.42.0');
    await _settle(tester);
    expect(find.text('Dishstash 1.42.0 is ready'), findsOneWidget, reason: 'a newer one is offered again');
    await tester.tap(find.byTooltip('Dismiss'));
    await _settle(tester);
    expect(find.byKey(const ValueKey('server-update')), findsNothing);
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(native, null);
    await tester.pumpWidget(const SizedBox());
    await _finish(tester, state);
  });

  testWidgets('AI usage: everyone together, then one person', (tester) async {
    await _prepare(tester);
    final state = _state();
    _usageAsked.clear();
    await tester.pumpWidget(_app(state, const UsageScreen()));
    await _settle(tester);
    expect(find.text('12 today'), findsOneWidget);
    expect(find.text('38 more than the 30 days before.'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('usage-of-2')));
    await _settle(tester);
    expect(_usageAsked.last, 'days=30&person=2');
    expect(find.text('38 left today'), findsOneWidget);
    await _shoot(tester, '21_usage');
    await tester.tapAt(tester.getTopRight(find.byKey(const ValueKey('usage-chart'))) + const Offset(-4, 40));
    await _settle(tester);
    expect(find.textContaining('12 uses today', findRichText: true), findsOneWidget);
    await tester.tap(find.text('90 days'));
    await _settle(tester);
    expect(_usageAsked.last, 'days=90&person=2');
    expect(find.text('This week'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('usage-of-all')));
    await _settle(tester);
    await tester.scrollUntilVisible(find.text('Ollama'), 200, scrollable: find.byType(Scrollable).first);
    expect(find.text('Tokens not told'), findsOneWidget);
    expect(find.text('402k tokens in, 118k out'), findsOneWidget);
    await _shoot(tester, '21b_usage_everyone');
    await _finish(tester, state);
  });

  testWidgets('AI usage in the dark', (tester) async {
    await _prepare(tester);
    final state = _state(saving: false)..user = User(id: 2, username: 'alex', displayName: 'Alex', isAdmin: false);
    _usageAsked.clear();
    await tester.pumpWidget(_app(state, const UsageScreen(), mode: ThemeMode.dark));
    await _settle(tester);
    expect(_usageAsked, ['days=30'], reason: 'only their own');
    expect(find.byKey(const ValueKey('usage-of-all')), findsNothing);
    await _shoot(tester, '21c_usage_dark');
    await _finish(tester, state);
  });

  testWidgets('the Updates page: what there is, and what happens with a new one', (tester) async {
    await _prepare(tester);
    final state = _state();
    const native = MethodChannel('dishstash/native');
    final asked = <String>[];
    var told = false;
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(native, (call) async {
      asked.add(call.method);
      if (call.method == 'mayNotify') told = true;
      return switch (call.method) { 'notificationsOn' || 'mayNotify' => told, 'mayInstall' => false, 'allowInstall' => true, _ => null };
    });
    final update = AppUpdate(current: '1.42.0');
    await update.serverHas('1.42.0');
    await tester.pumpWidget(_app(state, UpdatesScreen(update: update)));
    await _settle(tester);
    expect(find.text("You're up to date"), findsOneWidget);
    expect(find.byKey(const ValueKey('allow-messages')), findsOneWidget);
    expect(find.byKey(const ValueKey('allow-install')), findsNothing);
    await tester.tap(find.byKey(const ValueKey('update-mode-install')));
    await _settle(tester);
    expect(update.mode, UpdateMode.install);
    expect(asked, containsAll(['mayNotify', 'watchUpdates']));
    expect(find.byKey(const ValueKey('allow-messages')), findsNothing);
    expect(find.byKey(const ValueKey('allow-install')), findsOneWidget);
    await _shoot(tester, '20_updates');
    await update.serverHas('1.43.0');
    await _settle(tester);
    expect(find.text('1.43.0 is ready'), findsOneWidget);
    expect(find.byKey(const ValueKey('update-card')), findsOneWidget);
    await _shoot(tester, '20b_updates_ready');
    await tester.scrollUntilVisible(find.byKey(const ValueKey('update-news')), 200, scrollable: find.byType(Scrollable).last);
    await tester.tap(find.byKey(const ValueKey('update-news')));
    await _settle(tester);
    expect((await SharedPreferences.getInstance()).getBool('news_after_updates'), isFalse);
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(native, null);
    await tester.pumpWidget(const SizedBox());
    await _finish(tester, state);
  });

  testWidgets("after an update what's new shows by itself, once", (tester) async {
    await _prepare(tester);
    final version = RegExp(r'^version:\s*([^+\s]+)', multiLine: true).firstMatch(File('pubspec.yaml').readAsStringSync())!.group(1)!;
    final prefs = await SharedPreferences.getInstance();
    final state = _state();
    late BuildContext page;
    await tester.pumpWidget(_app(state, Builder(builder: (context) {
      page = context;
      return const Scaffold();
    })));
    await _settle(tester);
    Future<void> opened() async {
      unawaited(showWhatsNewOnce(page, version: version));
      await _settle(tester);
    }

    await prefs.remove('news_seen');
    await opened();
    expect(find.text('Got it'), findsNothing, reason: 'Dishstash is new on this phone');
    expect(prefs.getString('news_seen'), version);
    state.usedBefore = true;
    await prefs.setString('news_seen', '1.38.0');
    await opened();
    expect(find.byKey(ValueKey('version-$version')), findsOneWidget);
    expect(find.byKey(const ValueKey('version-1.38.0')), findsNothing, reason: 'that one was seen');
    await _shoot(tester, '18b_after_an_update');
    await tester.tap(find.text('Got it'));
    await _settle(tester);
    await opened();
    expect(find.text('Got it'), findsNothing, reason: 'once');
    await _finish(tester, state);
  });

  testWidgets('the guide: its topics, the search, a page and the question mark that opens it', (tester) async {
    await _prepare(tester);
    final state = _state();
    await tester.pumpWidget(_app(state, const SettingsScreen()));
    await _settle(tester);
    final guide = find.byKey(const ValueKey('guide'));
    await tester.scrollUntilVisible(guide, 300);
    await tester.ensureVisible(guide);
    await _settle(tester);
    await tester.tap(guide);
    await _shoot(tester, '21_guide');
    expect(find.text('Start here'), findsOneWidget);

    await tester.enterText(find.byKey(const ValueKey('guide-search')), 'restore backup');
    await _shoot(tester, '21b_guide_search');
    expect(find.text('Server backups (admin)'), findsOneWidget);
    await tester.tap(find.text('Server backups (admin)'));
    await _settle(tester);
    // opened at that heading, not at the top of its page
    expect(tester.getTopLeft(find.text('Server backups (admin)')).dy, lessThan(200));
    await tester.pageBack();
    await _settle(tester);
    await tester.enterText(find.byKey(const ValueKey('guide-search')), 'xylophone');
    await _settle(tester);
    expect(find.textContaining('Nothing in the guide has'), findsOneWidget);
    await _finish(tester, state);

    await _prepare(tester);
    final smart = _state();
    await tester.pumpWidget(_app(smart, const SmartImportScreen()));
    await _settle(tester);
    await tester.tap(find.byTooltip('How this works'));
    await _shoot(tester, '21c_guide_page');
    expect(find.text('Smart import and the AIs'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('on-this-page')));
    await _settle(tester);
    await tester.tap(find.widgetWithText(ListTile, 'Your own keys'));
    await _settle(tester);
    await tester.pump(const Duration(milliseconds: 400));
    final heading = find.byWidgetPredicate((widget) => widget is Semantics && widget.properties.header == true);
    expect(tester.getTopLeft(find.descendant(of: heading, matching: find.text('Your own keys'))).dy, lessThan(200));
    await _finish(tester, smart);
  });

  testWidgets('every page of the guide fits, also in big letters', (tester) async {
    final pages = guideContents(File('assets/guide/Home.md').readAsStringSync()).map((page) => page.page);
    for (final page in [guideFirstPage, ...pages]) {
      await _prepare(tester);
      final state = _state();
      await tester.pumpWidget(_app(
        state,
        Builder(builder: (context) => MediaQuery(
          data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(1.6)),
          child: GuidePageScreen(key: ValueKey(page), page: page),
        )),
      ));
      await _settle(tester);
      expect(find.byType(SingleChildScrollView), findsWidgets, reason: page);
      await _finish(tester, state);
    }
  });

  testWidgets('dark mode', (tester) async {
    await _prepare(tester);
    final state = _state(saving: false);
    await tester.pumpWidget(_app(state, const HomeShell(), mode: ThemeMode.dark));
    await _shoot(tester, '09_recipes_dark');
    await _finish(tester, state);

    await _prepare(tester);
    final detailState = _state();
    await tester.pumpWidget(_app(detailState, const RecipeScreen(recipeId: 1), mode: ThemeMode.dark));
    await _shoot(tester, '10_recipe_dark');
    await _finish(tester, detailState);
  });
}
