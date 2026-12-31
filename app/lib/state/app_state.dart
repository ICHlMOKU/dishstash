import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:ui';

import 'package:flutter/widgets.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../api/api.dart';
import '../api/models.dart';
import '../native.dart';
import '../util/actions.dart';
import '../util/app_log.dart';
import '../util/app_update.dart';
import '../util/evening.dart';
import '../util/foreground.dart';
import '../util/format.dart';
import '../util/kept.dart';
import '../util/kept_image.dart';
import '../util/secure_store.dart';
import '../util/units.dart';

/// Who is signed in, to which server, and the recipe imports that are running.
class AppState extends ChangeNotifier {
  String? server;
  String? token;
  User? user;
  bool aiEnabled = false;

  /// For the admin: a warning when cloud storage is nearly full or full, otherwise empty.
  String storageNote = '';

  /// How amounts and oven temperatures are shown: as written, metric or US. Kept on this phone.
  Units units = Units.asWritten;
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

  /// This phone's own copy of the recipes and lists, for when the server can't be reached.
  final Kept kept = Kept();

  AppState() {
    kept.offline.addListener(_onConnection);
  }

  Api get api => _api ??= Api(server ?? '', token, client: httpClient, kept: kept);

  Api _bare(String address) => Api(address, null, client: httpClient);

  bool get signedIn => server != null && token != null && user != null;

  /// Somebody was signed in already when the app was opened, so it isn't new on this phone.
  bool usedBefore = false;

  /// Opens what this phone kept. Whatever is wrong with it or with what answers, the app opens.
  Future<void> load() async {
    try {
      await _load();
    } catch (e, stack) {
      AppLog.error(e, stack, 'start');
    } finally {
      ready = true;
      notifyListeners();
    }
  }

  Future<void> _load() async {
    final prefs = await SharedPreferences.getInstance();
    server = prefs.getString('server');
    token = await SecureStore.read('token');
    // older versions kept the sign-in in the plain settings file: move it into the encrypted store
    final legacy = prefs.getString('token');
    if (legacy != null) {
      token ??= legacy;
      await SecureStore.write('token', token!);
      await prefs.remove('token');
      AppLog.info('Moved the sign-in into encrypted storage');
    }
    final savedUser = prefs.getString('user');
    if (savedUser != null) {
      try {
        user = User.fromJson(Map<String, dynamic>.from(jsonDecode(savedUser) as Map));
      } catch (_) {
        user = null; // damaged: the server says again who it is
      }
    }
    aiEnabled = prefs.getBool('ai_enabled') ?? false;
    usedBefore = signedIn;
    units = Units.fromName(prefs.getString('units'));
    _readIn(prefs.getString('reading'));
    _api = null;
    final folder = await Native.filesFolder();
    if (folder != null) {
      kept.directory = Directory('$folder/kept');
      PhotoStore.directory = Directory('$folder/photos');
      await kept.load();
      unawaited(PhotoStore.tidy());
    } else {
      kept.nowhere = true;
    }
    if (server != null && token != null) {
      try {
        // someone already signed in isn't kept waiting by a bad signal: the check carries on behind the recipes
        await (user == null ? refreshStatus() : refreshStatus().timeout(const Duration(seconds: 5)));
      } on TimeoutException {
        kept.failed();
      } on ApiException catch (e) {
        // offline: keep the saved account so recipes open once the phone is back online
        if (e.status == 401) await _forget();
      }
      if (user != null) {
        unawaited(loadJobs());
        unawaited(keepRecipes());
      }
    }
  }

  void _onConnection() {
    if (kept.offline.value || !signedIn) return;
    // back: send what waited, and show what changed meanwhile
    unawaited(sendTicks().then((_) => recipesChanged()));
    unawaited(refreshStatus().catchError((Object _) {}));
    unawaited(keepRecipes());
  }

  /// Sends the grocery ticks that wait.
  Future<void> sendTicks() => kept.sendTicks((tick) => _sendTick(tick, late: true));

  /// Ticks something on a list: on this phone at once, on the server now or as soon as it can be reached.
  Future<TickSent> tick(int list, GroceryItem item) {
    if (item.uid.isEmpty) return Future.value(TickSent.unknown); // a copy, or a server, of before 1.33
    final made = kept.tick(list, item.id, item.checked, uid: item.uid, name: item.name);
    if (kept.offline.value) return Future.value(TickSent.noConnection);
    var first = true;
    return kept.deliver(made, (tick) {
      final late = !first;
      first = false;
      return _sendTick(tick, late: late);
    });
  }

  /// [late]: some time after it was made, so what it was called then has to be what it's called now.
  Future<TickSent> _sendTick(Map<String, dynamic> tick, {required bool late}) async {
    if (!signedIn) return TickSent.noConnection;
    try {
      final told = await api.put('/api/lists/${tick['list']}/items/${tick['item']}', {'checked': tick['checked'], for (final key in ['uid', 'device', 'seq', 'old', if (late) 'was']) key: ?tick[key]});
      // Only the server's own "ok" says that it did it. Something in between answers in its own words, also as JSON.
      if (told is! Map || told['ok'] != true) return TickSent.noAnswer;
      if (told['unsure'] == true) return TickSent.unsure;
      if (told['newer'] == true && told['seq'] is int) return TickSent.newer(told['seq'] as int, told['checked'] == true);
      return TickSent.done;
    } on ApiException catch (e) {
      if (e.status == 401) return TickSent.noConnection;
      if (e.status == 429 || (e.unreachable && e.wait > Duration.zero)) return TickSent.later(e.wait);
      if (e.unreachable) return TickSent.noAnswer;
      if (e.temporary) return TickSent.trouble;
      AppLog.info("A tick wasn't used: ${e.message}", details: '${tick['was'] ?? ''}');
      return TickSent.gone;
    }
  }

  bool _keeping = false;
  bool _serverKeeps = true;

  /// Fetches the recipes this phone has no copy of yet, or an old one, so they all open without a connection, and
  /// every grocery list.
  Future<void> keepRecipes() async {
    if (_keeping || !_serverKeeps || !signedIn) return;
    _keeping = true;
    final mine = token; // someone else may sign in while this is under way
    try {
      final index = await api.get('/api/offline');
      if (index is! Map || index['recipes'] is! List) {
        _serverKeeps = false; // something else answers there
        return;
      }
      if (token != mine) return;
      final wanted = kept.missing(index['recipes'] as List);
      for (var i = 0; i < wanted.length && signedIn; i += 50) {
        final some = await api.post('/api/offline', {'ids': wanted.skip(i).take(50).toList()}) as Map;
        if (token != mine) return;
        kept.keepRecipes(some['recipes'] as List);
      }
      if (wanted.isNotEmpty) AppLog.info('Kept ${wanted.length} recipe${wanted.length == 1 ? '' : 's'} on this phone for offline');
      for (final list in ((await api.get('/api/lists')) as List).whereType<Map>().take(20)) {
        await api.get('/api/lists/${list['id']}');
      }
      if (token != mine) return;
      await api.get('/api/plan', query: {'start': dayKey(startOfWeek(DateTime.now())), 'days': '7'});
    } on ApiException catch (e) {
      if (e.status == 404 || e.status == 405) _serverKeeps = false; // a server older than the app
    } finally {
      _keeping = false;
    }
  }

  /// How amounts and oven temperatures are shown on this phone.
  Future<void> setUnits(Units value) async {
    if (units != value) AppLog.info('Units: ${value.label}', details: 'was ${units.label}');
    units = value;
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('units', value.name);
    // kept with the account too, so a reinstall or another phone gets it back
    if (signedIn) {
      unawaited(api.put('/api/me/settings', {'units': value.name}).then((_) {}, onError: (Object _) {}));
    }
  }

  /// The language each recipe was last read in on this phone, and the last one picked of all. A recipe opens the way you left it.
  Map<int, String> _reading = {};
  String _lastLanguage = '';

  void _readIn(String? saved) {
    try {
      final all = jsonDecode(saved ?? '{}') as Map;
      _lastLanguage = '${all['last'] ?? ''}';
      _reading = {for (final MapEntry(:key, :value) in (all['recipes'] as Map? ?? const {}).entries) int.parse('$key'): '$value'};
    } catch (_) {
      _reading = {}; // damaged: they open as they were written
    }
  }

  /// The language this recipe was last read in, or null for as it was written.
  String? readingOf(int recipe) => _reading[recipe];

  /// The language to offer: the one picked last, or this phone's own.
  String get myLanguage => _lastLanguage.isNotEmpty ? _lastLanguage : PlatformDispatcher.instance.locale.languageCode;

  /// [language] is null for the recipe as it was written.
  Future<void> readsIn(int recipe, String? language) async {
    _reading.remove(recipe);
    if (language != null) {
      _reading[recipe] = language;
      _lastLanguage = language;
      while (_reading.length > 1000) {
        _reading.remove(_reading.keys.first);
      }
    }
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('reading', jsonEncode({'last': _lastLanguage, 'recipes': {for (final MapEntry(:key, :value) in _reading.entries) '$key': value}}));
  }

  /// The choices kept with the account, from the server: they win over this phone's, which may be a reinstall.
  Future<void> _takeSettings(Object? remote) async {
    if (remote is! Map) return;
    final name = remote['units'];
    if (name is String) {
      final saved = Units.fromName(name);
      if (saved != units) {
        units = saved;
        final prefs = await SharedPreferences.getInstance();
        await prefs.setString('units', saved.name);
        AppLog.info('Units from your account: ${saved.label}');
      }
    }
  }

  Future<void> _save() async {
    final prefs = await SharedPreferences.getInstance();
    if (server != null) {
      await prefs.setString('server', server!);
    } else {
      await prefs.remove('server');
    }
    if (token != null) {
      await SecureStore.write('token', token!);
    } else {
      await SecureStore.delete('token');
    }
    await prefs.remove('token');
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
    await _forgetSeen();
    await EveningReminder.instance.forget();
    _looked = null;
    serverUpdate = serverUpdateSoon = '';
    await AppUpdate.instance.watch('');
    await _save();
  }

  /// Nothing the last person saw or signed in to stays on this phone for the next.
  Future<void> _forgetSeen() async {
    forgetNames();
    _readIn(null);
    await (await SharedPreferences.getInstance()).remove('reading');
    PaintingBinding.instance.imageCache
      ..clear()
      ..clearLiveImages();
    await Native.forgetSignIns(); // the Instagram, TikTok and Facebook pages' own
    await kept.clear();
    await PhotoStore.clear();
  }

  /// Tests a server address without connecting to it: is Dishstash there, which version, and if not, why not.
  Future<ServerCheck> checkServer(String address) async {
    final normalized = Api.normalizeServer(address);
    if (normalized.isEmpty) return const ServerCheck('', problem: 'Type your server address first.');
    final uri = Uri.tryParse(normalized);
    if (uri == null || uri.host.isEmpty) {
      return ServerCheck(normalized, problem: "That isn't an address. Type it like recipes.yourdomain.com or 192.168.1.20:8484.");
    }
    final host = uri.host;
    final port = uri.hasPort ? uri.port : (uri.scheme == 'https' ? 443 : 80);
    if (uri.scheme == 'http' && !Api.isHomeAddress(host)) {
      return ServerCheck(normalized,
          problem: 'Use https:// for an address on the internet: plain http:// would send your password and '
              'recipes unprotected. Plain http is only for addresses on your home network.');
    }
    try {
      final health = await _bare(normalized).get('/api/health', timeout: const Duration(seconds: 15));
      if (health is! Map || health['app'] != 'dishstash') {
        return ServerCheck(normalized,
            problem: "Something answered at $host, but it isn't Dishstash. Check the port number, and that your "
                'domain points to the Dishstash container.');
      }
      final version = health['version']?.toString() ?? '';
      return ServerCheck(normalized, version: version.split('-').first);
    } on ApiException catch (e) {
      final String problem;
      switch (e.reason) {
        case 'format':
          problem = "Something answered at $host, but it isn't Dishstash. On a hotel's or shop's Wi-Fi, sign in to that "
              'Wi-Fi first.';
        case 'lookup':
          problem = "Can't find $host. Check the spelling, and that this phone is online.";
        case 'refused':
          problem = '$host was found, but nothing answered on port $port. Check the port number and that the '
              'Dishstash container is running.';
        case 'offline':
          problem = 'This phone is offline.';
        case 'timeout':
          problem = "$host didn't answer within 15 seconds. Check the port number and that your server is on.";
        case 'secure':
          problem = uri.scheme == 'https'
              ? "$host was found, but its secure (https) connection failed. If it's an address on your home "
                  'network, type http:// in front of it.'
              : "$host was found, but the connection failed. Check the address starts with the right http or https.";
        case 'unreachable':
          problem = "Can't reach $host. Check the address and that this phone is online.";
        default:
          if (e.status == 404) {
            problem = "Something answered at $host, but it isn't Dishstash. Check the port number, and that your "
                'domain points to the Dishstash container.';
          } else if (e.status == 502 || e.status == 503 || e.status == 504 || e.status >= 520) {
            problem = "$host works, but the server behind it didn't answer (error ${e.status}). Check the Dishstash "
                'container is running and that your tunnel or proxy points to it.';
          } else {
            problem = '$host answered with error ${e.status}: ${e.message}';
          }
      }
      return ServerCheck(normalized, problem: problem);
    }
  }

  /// Checks the address is an Dishstash server. Returns true when it still needs its first account.
  Future<bool> connect(String address) async {
    final check = await checkServer(address);
    if (!check.ok) throw ApiException(check.problem!);
    final normalized = check.address;
    AppLog.info('Connecting to $normalized${check.version.isEmpty ? '' : ' (Dishstash ${check.version})'}');
    final probe = _bare(normalized);
    final status = await probe.get('/api/auth/status');
    if (status is! Map) throw ApiException("Something answered there, but it isn't Dishstash.");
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
    if (user?.mustChangePassword != true) {
      unawaited(loadJobs());
      unawaited(keepRecipes());
    }
    notifyListeners();
  }

  Future<void> login(String username, String password) async {
    final result = await _bare(server!).post('/api/auth/login', {'username': username.trim(), 'password': password});
    await _signedIn(result);
  }

  Future<void> setupFirstAccount(String username, String password, String name, String setupCode) async {
    final result = await _bare(server!).post('/api/auth/setup',
        {'username': username.trim(), 'password': password, 'display_name': name.trim(), 'setup_code': setupCode.trim()});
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
    final status = await api.get('/api/auth/status');
    if (status is! Map) throw ApiException("Your server's address answers, but not with Dishstash.", 200, 'format');
    final rawUser = status['user'];
    aiEnabled = status['ai_enabled'] == true;
    storageNote = (status['storage_note'] ?? '').toString();
    await _takeSettings(status['settings']);
    if (rawUser is Map) {
      user = User.fromJson(Map<String, dynamic>.from(rawUser));
      await _save();
      AppLog.fact('Account', '${user!.displayName}${user!.isAdmin ? ' (admin)' : ''}, units ${units.label}');
      AppLog.fact('AI', aiEnabled ? 'on' : 'off');
      unawaited(_noteServer());
    } else {
      await _forget();
    }
    notifyListeners();
  }

  /// A newer Dishstash than the server has, for its admin; or ''.
  String serverUpdate = '';
  String _hiddenServerUpdate = '';

  /// One that only just came out: it can take a while until the server can have it.
  String serverUpdateSoon = '';
  DateTime? _looked;
  bool _closed = false;

  bool get showsServerUpdate => serverUpdate.isNotEmpty && serverUpdate != _hiddenServerUpdate && user?.isAdmin == true;

  Future<void> hideServerUpdate() async {
    _hiddenServerUpdate = serverUpdate;
    notifyListeners();
    await (await SharedPreferences.getInstance()).setString('server_update_hidden', serverUpdate);
  }

  /// Whether the server has a newer version than this app and, for its admin, whether there is a newer one than the server has.
  /// [tapped]: somebody wants to know now. False when the server didn't answer.
  Future<bool> lookForUpdate({bool tapped = false}) async {
    final now = DateTime.now(), looked = _looked;
    if (!signedIn) return false;
    if (!tapped && looked != null && now.difference(looked).abs() < const Duration(minutes: 5)) return true;
    if (looked == null) await AppUpdate.instance.watch(server ?? '', admin: user?.isAdmin == true);
    _looked = now;
    try {
      final health = await api.get('/api/health');
      if (health is Map) {
        // a download it starts goes on by itself
        final had = AppUpdate.instance.serverHas('${health['version'] ?? ''}');
        tapped ? unawaited(had) : await had;
      }
    } on ApiException catch (e) {
      if (tapped) AppLog.warning("Couldn't look for an update: ${e.message}");
      return false;
    }
    if (user?.isAdmin != true) return true;
    try {
      final said = await api.get(tapped ? '/api/update?now=true' : '/api/update');
      _hiddenServerUpdate = (await SharedPreferences.getInstance()).getString('server_update_hidden') ?? '';
      if (_closed) return true;
      final before = serverUpdate;
      serverUpdate = said is Map ? '${said['latest'] ?? ''}' : '';
      serverUpdateSoon = said is Map ? '${said['soon'] ?? ''}' : '';
      if (serverUpdate.isNotEmpty && serverUpdate != before) AppLog.info('Dishstash $serverUpdate is out; the server has ${AppUpdate.instance.onServer}');
      notifyListeners();
    } on ApiException {
      // a server of before 1.41 doesn't know
    }
    return true;
  }

  /// The server's address and version, for the top of the log.
  Future<void> _noteServer() async {
    try {
      final health = await api.get('/api/health');
      if (health is Map) AppLog.fact('Server', '$server, Dishstash ${health['version']}');
    } on ApiException {
      AppLog.fact('Server', '$server');
    }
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
    AppLog.info('Left the server $server to use a different one');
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
    unawaited(_forgetSeen());
    unawaited(_save());
    notifyListeners();
  }

  DateTime? _sending;

  /// The browser is taking over to send a file with recipes: when the person comes back, there may be new ones.
  void expectRecipes() => _sending = DateTime.now();

  /// The app is on the screen again.
  void cameBack() {
    _serverKeeps = true; // it may have been updated, or only been starting, when it said it couldn't
    final since = _sending;
    if (since == null || !signedIn) return;
    if (DateTime.now().difference(since) > const Duration(hours: 1)) _sending = null;
    recipesChanged();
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
    unawaited(keepRecipes());
  }

  // imports ------------------------------------------------------------------

  /// Imports that were still running when this phone last looked, so their result is worth showing.
  final Set<String> _watched = {};
  final Set<String> _reported = {};

  /// Writes how an import this phone started ended in the phone's log, once: what was saved, a note such as
  /// "Saved without its TikTok video: …", or why it failed. Before, the log only said an import had started.
  void _report(ImportJob job) {
    if (job.busy || !_watched.contains(job.id) || !_reported.add(job.id)) return;
    final note = job.message.trim();
    if (job.failed) {
      AppLog.warning('Import failed: ${note.isEmpty ? 'no reason given' : note}');
    } else if (note.startsWith('Saved without')) {
      AppLog.warning('Imported "${job.recipe?.title ?? 'a recipe'}". $note');
    } else {
      AppLog.info('Imported "${job.recipe?.title ?? 'a recipe'}"${note.isEmpty ? '' : '. $note'}');
    }
  }

  Future<void> loadJobs() async {
    try {
      final data = await api.get('/api/imports');
      final all = listOf(data, ImportJob.fromJson);
      for (final job in all) {
        if (job.busy) _watched.add(job.id);
      }
      // finished imports from earlier visits are old news; failed ones stay so their reason can be read
      jobs = all.where((j) => j.busy || j.failed || _watched.contains(j.id)).toList();
      jobs.forEach(_report);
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

  /// Stops saving this one. False when it was just saved after all: then it's on the list as saved.
  Future<bool> cancelJob(ImportJob job) async {
    final answer = await api.delete('/api/imports/${job.id}');
    final cancelled = answer is Map && answer['cancelled'] == true;
    if (cancelled) {
      _watched.remove(job.id);
      jobs = jobs.where((j) => j.id != job.id).toList();
      AppLog.info('Cancelled saving a recipe', details: job.input);
      notifyListeners();
    } else {
      await loadJobs();
    }
    return cancelled;
  }

  void _pollIfBusy() {
    if (_poller != null && _poller!.isActive) return;
    if (!jobs.any((j) => j.busy)) return;
    _poller = Timer.periodic(const Duration(seconds: 2), (_) {
      if (appInForeground) _poll();
    });
  }

  bool _polling = false;

  Future<void> _poll() async {
    if (_polling) return; // the last look is still waiting for an answer
    _polling = true;
    try {
      await _look();
    } finally {
      _polling = false;
    }
  }

  Future<void> _look() async {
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
        _report(updated);
      } on ApiException catch (e) {
        if (e.status == 404) {
          jobs = jobs.where((j) => j.id != job.id).toList();
        }
      }
    }
    if (finished) {
      recipesVersion++;
      unawaited(keepRecipes());
    }
    notifyListeners();
    if (!jobs.any((j) => j.busy)) _poller?.cancel();
  }

  @override
  void dispose() {
    _closed = true;
    _poller?.cancel();
    kept.offline.removeListener(_onConnection);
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

/// What testing a server address found: Dishstash and its version, or the [problem] in plain words.
class ServerCheck {
  const ServerCheck(this.address, {this.version = '', this.problem});

  /// The address as the app will use it, with http:// or https:// in front.
  final String address;

  /// The server's version ("1.5.0"), empty for a server too old to say.
  final String version;
  final String? problem;

  bool get ok => problem == null;

  /// Plain http (only allowed on the home network): nothing is encrypted on the way.
  bool get unencrypted => address.startsWith('http://');
}
