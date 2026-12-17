import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../state/app_state.dart';
import '../theme.dart';
import '../util/format.dart';
import '../widgets/common.dart';
import 'folders_tab.dart';
import 'groceries_tab.dart';
import 'incoming.dart';
import 'plan_tab.dart';
import 'recipes_tab.dart';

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

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) => _checkClipboard());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _groceryRequest.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _checkClipboard();
      final app = AppScope.read(context);
      unawaited(app.loadJobs());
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
          await handleIncoming(context, text, _openGroceries);
        }
        _handling = false;
      });
    }
  }

  void _openGroceries(int listId) {
    setState(() => _tab = 3);
    _groceryRequest.value = listId;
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
    final theme = Theme.of(context);
    return Scaffold(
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
          if (_copiedLink != null) _CopiedLinkBar(url: _copiedLink!, onImport: _importCopied, onDismiss: () => setState(() => _copiedLink = null)),
          NavigationBar(
            selectedIndex: _tab,
            backgroundColor: theme.colorScheme.surface,
            indicatorColor: theme.colorScheme.primaryContainer,
            onDestinationSelected: (index) => setState(() => _tab = index),
            destinations: const [
              NavigationDestination(icon: Icon(Icons.restaurant_menu_outlined), selectedIcon: Icon(Icons.restaurant_menu), label: 'Recipes'),
              NavigationDestination(icon: Icon(Icons.folder_outlined), selectedIcon: Icon(Icons.folder), label: 'Folders'),
              NavigationDestination(icon: Icon(Icons.calendar_month_outlined), selectedIcon: Icon(Icons.calendar_month), label: 'Plan'),
              NavigationDestination(icon: Icon(Icons.shopping_basket_outlined), selectedIcon: Icon(Icons.shopping_basket), label: 'Groceries'),
            ],
          ),
        ],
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
