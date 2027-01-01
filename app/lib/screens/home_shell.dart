import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/evening.dart';
import '../util/app_log.dart';
import '../util/app_update.dart';
import '../util/format.dart';
import '../widgets/common.dart';
import '../widgets/offline_bar.dart';
import '../widgets/timers_bar.dart';
import 'add_sheet.dart';
import 'folders_tab.dart';
import 'groceries_tab.dart';
import 'incoming.dart';
import 'plan_tab.dart';
import 'recipes_tab.dart';
import 'whats_new_screen.dart';

/// The four tabs: Recipes, Folders, Plan and Groceries.
class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> with WidgetsBindingObserver {
  int _tab = 0;
  final _groceryRequest = ValueNotifier<int?>(null);
  String? _copiedLink;
  bool _handling = false;
  bool _away = false; // behind another app

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) => _checkClipboard());
    WidgetsBinding.instance.addPostFrameCallback((_) {
      // not over a link that was just shared to the app: then the next time it's opened
      if (mounted && AppScope.read(context).pendingIncoming == null && !_handling) unawaited(showWhatsNewOnce(context));
    });
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      final api = AppScope.read(context).api;
      await EveningReminder.instance.load();
      await EveningReminder.instance.refresh(api);
    });
    WidgetsBinding.instance.addPostFrameCallback((_) => unawaited(AppScope.read(context).lookForUpdate()));
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _groceryRequest.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // in the log, so a "can't reach the server" can be told apart from the phone cutting a background app's internet
    if (state == AppLifecycleState.paused && !_away) {
      _away = true;
      AppLog.info('Dishstash went to the background');
      // nothing half done is open: a recipe being written, or one being cooked
      final home = ModalRoute.of(context)?.isCurrent ?? false;
      unawaited(Native.leftOpen(!home));
      if (home) unawaited(AppUpdate.instance.left());
    }
    if (state == AppLifecycleState.resumed) {
      if (_away) AppLog.info('Back in Dishstash');
      _away = false;
      _checkClipboard();
      final app = AppScope.read(context);
      app.cameBack();
      unawaited(app.loadJobs());
      unawaited(app.keepRecipes());
      unawaited(AppUpdate.instance.cameBack());
      unawaited(app.lookForUpdate());
      unawaited(EveningReminder.instance.refresh(app.api));
    }
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final state = AppScope.of(context);
    if (state.pendingIncoming != null && !_handling) {
      _handling = true;
      WidgetsBinding.instance.addPostFrameCallback((_) async {
        final text = state.takeIncoming();
        if (text != null && mounted) {
          await handleIncoming(context, text, _openGroceries, () => _openTab(2, const PlanTab()));
        }
        _handling = false;
      });
    }
  }

  void _openGroceries(int? listId) {
    if (listId == null) return _openTab(3, GroceriesTab(requestedList: _groceryRequest));
    setState(() => _tab = 3);
    _groceryRequest.value = listId;
  }

  /// From the widget. Over whatever is open, such as a recipe being cooked or written, it opens as a page of its own, so nothing is lost.
  void _openTab(int tab, Widget page) {
    if (ModalRoute.of(context)?.isCurrent ?? true) {
      setState(() => _tab = tab);
    } else {
      Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));
    }
  }

  /// Offers to import a link you just copied (Instagram's and TikTok's "Copy link").
  Future<void> _checkClipboard() async {
    ClipboardData? data;
    try {
      data = await Clipboard.getData(Clipboard.kTextPlain);
    } on Exception {
      // no clipboard to read (or the phone refused): nothing to offer
      return;
    }
    final url = firstUrl(data?.text ?? '');
    if (url == null) return;
    final prefs = await SharedPreferences.getInstance();
    if (prefs.getString('clip_offered') == url) return;
    await prefs.setString('clip_offered', url);
    if (mounted) setState(() => _copiedLink = url);
  }

  Future<void> _importCopied() async {
    final url = _copiedLink;
    setState(() => _copiedLink = null);
    if (url == null) return;
    try {
      await AppScope.read(context).importLink(url);
      if (mounted) showMessage(context, 'Saving the recipe…');
    } catch (e) {
      if (mounted) showError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    // dark clock and battery on a light page; the big photo on the first page asks for white ones itself
    final style = Theme.of(context).brightness == Brightness.dark ? SystemUiOverlayStyle.light : SystemUiOverlayStyle.dark;
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: style.copyWith(statusBarColor: Colors.transparent),
      child: Scaffold(
      body: IndexedStack(
        index: _tab,
        children: [
          const RecipesTab(),
          const FoldersTab(),
          const PlanTab(),
          GroceriesTab(requestedList: _groceryRequest),
        ],
      ),
      bottomNavigationBar: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const TimersBar(),
          OfflineBar(kept: AppScope.of(context).kept),
          if (_copiedLink != null) _CopiedLinkBar(url: _copiedLink!, onImport: _importCopied, onDismiss: () => setState(() => _copiedLink = null)),
          _Dock(
            tab: _tab,
            onTab: (index) {
              if (index != _tab) AppLog.info('Opened ${const ['Recipes', 'Folders', 'Plan', 'Groceries'][index]}');
              setState(() => _tab = index);
            },
            onAdd: () => showAddSheet(context),
          ),
        ],
      ),
      ),
    );
  }
}

/// The floating menu bar: two tabs, the saffron + for saving a recipe, two tabs.
class _Dock extends StatelessWidget {
  const _Dock({required this.tab, required this.onTab, required this.onAdd});

  final int tab;
  final ValueChanged<int> onTab;
  final VoidCallback onAdd;

  static const _tabs = [
    (Icons.restaurant_menu_outlined, Icons.restaurant_menu, 'Recipes'),
    (Icons.folder_outlined, Icons.folder, 'Folders'),
    (Icons.calendar_month_outlined, Icons.calendar_month, 'Plan'),
    (Icons.shopping_basket_outlined, Icons.shopping_basket, 'Groceries'),
  ];

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final dark = Theme.of(context).brightness == Brightness.dark;
    return SafeArea(
      top: false,
      minimum: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 6, 14, 0),
        child: Container(
          height: 70,
          padding: const EdgeInsets.symmetric(horizontal: 6),
          decoration: BoxDecoration(
            color: scheme.surfaceContainerLowest,
            borderRadius: BorderRadius.circular(35),
            border: dark ? Border.all(color: scheme.outlineVariant) : null,
            boxShadow: dark
                ? null
                : [BoxShadow(color: Palette.inkLight.withValues(alpha: 0.12), blurRadius: 28, offset: const Offset(0, 10))],
          ),
          child: Row(
            children: [
              _tabButton(context, 0),
              _tabButton(context, 1),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 6),
                child: Tooltip(
                  message: 'Add recipe',
                  child: Material(
                    color: Palette.saffron,
                    shape: const CircleBorder(),
                    child: InkWell(
                      customBorder: const CircleBorder(),
                      onTap: onAdd,
                      child: const SizedBox(
                        width: 54,
                        height: 54,
                        child: Icon(Icons.add_rounded, color: Palette.onSaffron, size: 30),
                      ),
                    ),
                  ),
                ),
              ),
              _tabButton(context, 2),
              _tabButton(context, 3),
            ],
          ),
        ),
      ),
    );
  }

  Widget _tabButton(BuildContext context, int index) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final (icon, selectedIcon, label) = _tabs[index];
    final on = tab == index;
    final color = on ? scheme.onSurface : scheme.onSurfaceVariant;
    return Expanded(
      child: Semantics(
        button: true,
        selected: on,
        label: label,
        excludeSemantics: true,
        child: InkResponse(
          key: ValueKey('tab-$label'),
          onTap: () => onTab(index),
          radius: 34,
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              AnimatedContainer(
                duration: const Duration(milliseconds: 180),
                width: 46,
                height: 28,
                decoration: BoxDecoration(
                  color: on ? scheme.primaryContainer : Colors.transparent,
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Icon(on ? selectedIcon : icon, size: 22, color: on ? scheme.onPrimaryContainer : color),
              ),
              const SizedBox(height: 3),
              Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.bodySmall?.copyWith(
                  fontSize: 11.5,
                  height: 1.2,
                  fontWeight: on ? FontWeight.w800 : FontWeight.w600,
                  color: color,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CopiedLinkBar extends StatelessWidget {
  const _CopiedLinkBar({required this.url, required this.onImport, required this.onDismiss});

  final String url;
  final VoidCallback onImport;
  final VoidCallback onDismiss;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final host = Uri.tryParse(url)?.host.replaceFirst('www.', '') ?? url;
    return Container(
      margin: const EdgeInsets.fromLTRB(12, 0, 12, 8),
      padding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
      decoration: BoxDecoration(
        color: theme.colorScheme.primaryContainer,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        children: [
          Icon(Icons.content_paste_go, color: theme.colorScheme.onPrimaryContainer),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text('Save the link you copied?', style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.onPrimaryContainer)),
                Text(host, maxLines: 1, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodySmall),
              ],
            ),
          ),
          FilledButton(
            onPressed: onImport,
            style: FilledButton.styleFrom(backgroundColor: Palette.saffron, foregroundColor: Palette.onSaffron),
            child: const Text('Save'),
          ),
          IconButton(onPressed: onDismiss, icon: const Icon(Icons.close), tooltip: 'Not now'),
        ],
      ),
    );
  }
}
