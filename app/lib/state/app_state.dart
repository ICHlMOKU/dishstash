import 'dart:async';
import 'dart:convert';

import 'package:flutter/widgets.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../api/api.dart';
import '../api/models.dart';

/// Who is signed in, to which server, and the recipe imports that are running.
class AppState extends ChangeNotifier {
  String? server;
  String? token;
  User? user;
  bool aiEnabled = false;
  bool ready = false;

  /// Something shared into the app (a link, text or an dishstash:// link) waiting to be handled.
  String? pendingIncoming;

  /// Imports started from this phone or still on the server's recent list.
  List<ImportJob> jobs = [];

  /// Goes up whenever recipes change, so lists know to reload.
  int recipesVersion = 0;

  /// Screenshot tests hand in a fake connection here; the app itself leaves it empty.
  http.Client? httpClient;

  Timer? _poller;
  Api? _api;

  Api get api => _api ??= Api(server ?? '', token, client: httpClient);

  Api _bare(String address) => Api(address, null, client: httpClient);

  bool get signedIn => server != null && token != null && user != null;

  Future<void> load() async {
    final prefs = await SharedPreferences.getInstance();
    server = prefs.getString('server');
    token = prefs.getString('token');
    final savedUser = prefs.getString('user');
    if (savedUser != null) {
      try {
        user = User.fromJson(Map<String, dynamic>.from(jsonDecode(savedUser) as Map));
      } on FormatException {
        user = null;
      }
    }
    aiEnabled = prefs.getBool('ai_enabled') ?? false;
    _api = null;
    if (server != null && token != null) {
      try {
        await refreshStatus();
      } on ApiException catch (e) {
        // offline: keep the saved account so recipes open once the phone is back online
        if (e.status == 401) await _forget();
      }
      if (user != null) unawaited(loadJobs());
    }
    ready = true;
    notifyListeners();
  }

  Future<void> _save() async {
    final prefs = await SharedPreferences.getInstance();
    if (server != null) {
      await prefs.setString('server', server!);
    } else {
      await prefs.remove('server');
    }
    if (token != null) {
      await prefs.setString('token', token!);
    } else {
      await prefs.remove('token');
    }
    if (user != null) {
      await prefs.setString('user', jsonEncode(user!.toJson()));
    } else {
      await prefs.remove('user');
    }
    await prefs.setBool('ai_enabled', aiEnabled);
  }

  Future<void> _forget() async {
    token = null;
    user = null;
    jobs = [];
    _api = null;
    _poller?.cancel();
    await _save();
  }

  /// Checks the address is an Dishstash server. Returns true when it still needs its first account.
  Future<bool> connect(String address) async {
    final normalized = Api.normalizeServer(address);
    if (normalized.isEmpty) throw ApiException('Type your server address first.');
    final probe = _bare(normalized);
    final health = await probe.get('/api/health');
    if (health is! Map || health['app'] != 'dishstash') {
      throw ApiException("That address doesn't look like an Dishstash server.");
    }
    final status = await probe.get('/api/auth/status') as Map;
    server = normalized;
    _api = null;
    await _save();
    notifyListeners();
    return status['setup_needed'] == true;
  }

  Future<void> _signedIn(dynamic result) async {
    if (result is! Map || result['token'] is! String) {
      throw ApiException('The server answered in a way the app does not understand. Update the server.');
    }
    token = result['token'] as String;
    _api = null;
    await refreshStatus();
    unawaited(loadJobs());
    notifyListeners();
  }

  Future<void> login(String username, String password) async {
    final result = await _bare(server!).post('/api/auth/login', {'username': username.trim(), 'password': password});
    await _signedIn(result);
  }

  Future<void> setupFirstAccount(String username, String password, String name) async {
    final result = await _bare(server!)
        .post('/api/auth/setup', {'username': username.trim(), 'password': password, 'display_name': name.trim()});
    await _signedIn(result);
  }

  /// Makes an account with an invite link; the invite's folder or list is shared straight away.
  Future<Map<String, dynamic>> register(String username, String password, String name, String invite) async {
    final result = await _bare(server!).post('/api/auth/register', {
      'username': username.trim(),
      'password': password,
      'display_name': name.trim(),
      'invite': invite,
    });
    await _signedIn(result);
    return Map<String, dynamic>.from(result as Map);
  }

  Future<void> refreshStatus() async {
    final status = await api.get('/api/auth/status') as Map;
    final rawUser = status['user'];
    aiEnabled = status['ai_enabled'] == true;
    if (rawUser is Map) {
      user = User.fromJson(Map<String, dynamic>.from(rawUser));
      await _save();
    } else {
      await _forget();
    }
    notifyListeners();
  }

  Future<void> signOut() async {
    try {
      await api.post('/api/auth/logout');
    } on ApiException {
      // signed out on this phone either way
    }
    await _forget();
    notifyListeners();
  }

  Future<void> changeServer() async {
    await signOut();
    server = null;
    _api = null;
    await _save();
    notifyListeners();
  }

  void setServerFromLink(String address) {
    final normalized = Api.normalizeServer(address);
    if (normalized.isEmpty || normalized == server) return;
    server = normalized;
    token = null;
    user = null;
    _api = null;
    unawaited(_save());
    notifyListeners();
  }

  void receive(String text) {
    pendingIncoming = text;
    notifyListeners();
  }

  String? takeIncoming() {
    final text = pendingIncoming;
    pendingIncoming = null;
    return text;
  }

  void recipesChanged() {
    recipesVersion++;
    notifyListeners();
  }

  // imports ------------------------------------------------------------------

  /// Imports that were still running when this phone last looked, so their result is worth showing.
  final Set<String> _watched = {};

  Future<void> loadJobs() async {
    try {
      final data = await api.get('/api/imports');
      final all = listOf(data, ImportJob.fromJson);
      for (final job in all) {
        if (job.busy) _watched.add(job.id);
      }
      // finished imports from earlier visits are old news; failed ones stay so their reason can be read
      jobs = all.where((j) => j.busy || j.failed || _watched.contains(j.id)).toList();
      notifyListeners();
      _pollIfBusy();
    } on ApiException {
      // the list fills in on the next refresh
    }
  }

  void _addJob(dynamic data) {
    final job = ImportJob.fromJson(Map<String, dynamic>.from(data as Map));
    _watched.add(job.id);
    jobs = [job, ...jobs.where((j) => j.id != job.id)];
    notifyListeners();
    _pollIfBusy();
  }

  Future<void> importLink(String url, {int? folderId}) async {
    _addJob(await api.post('/api/imports', {'url': url, 'folder_id': folderId}));
  }

  Future<void> importText(String text, {int? folderId}) async {
    _addJob(await api.post('/api/imports', {'text': text, 'folder_id': folderId}));
  }

  Future<void> importPhotos(List<UploadFile> photos, {int? folderId}) async {
    _addJob(await api.upload('/api/imports/photos', 'files', photos,
        fields: folderId != null ? {'folder_id': '$folderId'} : null));
  }

  Future<void> dismissJob(ImportJob job) async {
    jobs = jobs.where((j) => j.id != job.id).toList();
    notifyListeners();
    try {
      await api.delete('/api/imports/${job.id}');
    } on ApiException {
      // it disappears from the server's list within a day anyway
    }
  }

  void _pollIfBusy() {
    if (_poller != null && _poller!.isActive) return;
    if (!jobs.any((j) => j.busy)) return;
    _poller = Timer.periodic(const Duration(seconds: 2), (_) => _poll());
  }

  Future<void> _poll() async {
    final busy = jobs.where((j) => j.busy).toList();
    if (busy.isEmpty) {
      _poller?.cancel();
      return;
    }
    var finished = false;
    for (final job in busy) {
      try {
        final data = await api.get('/api/imports/${job.id}');
        final updated = ImportJob.fromJson(Map<String, dynamic>.from(data as Map));
        jobs = [for (final j in jobs) j.id == updated.id ? updated : j];
        if (!updated.busy) finished = true;
      } on ApiException catch (e) {
        if (e.status == 404) {
          jobs = jobs.where((j) => j.id != job.id).toList();
        }
      }
    }
    if (finished) recipesVersion++;
    notifyListeners();
    if (!jobs.any((j) => j.busy)) _poller?.cancel();
  }

  @override
  void dispose() {
    _poller?.cancel();
    super.dispose();
  }
}

/// Makes [AppState] reachable from any screen: `AppScope.of(context)`.
class AppScope extends InheritedNotifier<AppState> {
  const AppScope({super.key, required AppState state, required super.child}) : super(notifier: state);

  static AppState of(BuildContext context) {
    final scope = context.dependOnInheritedWidgetOfExactType<AppScope>();
    assert(scope != null, 'AppScope is missing');
    return scope!.notifier!;
  }

  /// Reads the state without rebuilding when it changes (for button handlers).
  static AppState read(BuildContext context) {
    final scope = context.getInheritedWidgetOfExactType<AppScope>();
    return scope!.notifier!;
  }
}
