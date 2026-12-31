import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../util/app_log.dart';
import '../util/app_update.dart';
import '../widgets/common.dart';
import '../widgets/update_card.dart';
import 'guide_screen.dart';
import 'whats_new_screen.dart';

/// Who makes Dishstash.
const String developerName = 'Armin (ICHlMOKU)';

const String sourceUrl = 'https://github.com/ICHlMOKU/dishstash';
const String guideUrl = '$sourceUrl/wiki';
const String reportUrl = '$sourceUrl/issues/new';

/// Settings → About Dishstash: the app, who made it, what's new in each version, help and licences.
class AboutScreen extends StatefulWidget {
  const AboutScreen({super.key});

  @override
  State<AboutScreen> createState() => _AboutScreenState();
}

class _AboutScreenState extends State<AboutScreen> {
  /// The connected server's version ("1.10.0"), once it has answered.
  String _serverVersion = '';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _askServer());
  }

  Future<void> _askServer() async {
    try {
      final health = await AppScope.read(context).api.get('/api/health') as Map;
      final version = (health['version']?.toString() ?? '').split('-').first;
      unawaited(AppUpdate.instance.serverHas(version));
      if (mounted) setState(() => _serverVersion = version);
    } catch (_) {
      // offline or an old server: the line just isn't shown
    }
  }

  Future<void> _open(String url) async {
    final opened = await Native.openUrl(url);
    if (!opened && mounted) showMessage(context, 'Couldn\'t open $url');
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final muted = theme.colorScheme.onSurfaceVariant;
    return Scaffold(
      appBar: AppBar(title: Text('About', style: theme.textTheme.titleLarge)),
      body: ListView(
        padding: const EdgeInsets.only(bottom: 32),
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(24, 12, 24, 8),
            child: Column(
              children: [
                ClipRRect(
                  borderRadius: BorderRadius.circular(24),
                  child: Image.asset('assets/icon.png', width: 96, height: 96, semanticLabel: 'Dishstash'),
                ),
                const SizedBox(height: 18),
                Text('Dishstash', style: theme.textTheme.displaySmall),
                const SizedBox(height: 8),
                Text(
                  'Every recipe you save from Instagram, TikTok and the web, in one place, on your own server.',
                  textAlign: TextAlign.center,
                  style: theme.textTheme.bodyLarge?.copyWith(color: muted),
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 0),
            child: Card(
              margin: EdgeInsets.zero,
              child: ListTile(
                key: const ValueKey('developer'),
                contentPadding: const EdgeInsets.fromLTRB(16, 10, 12, 10),
                leading: const Avatar(developerName, size: 48),
                title: Text('Made by $developerName', style: theme.textTheme.titleMedium),
                subtitle: const Text('Developer. Source code on GitHub'),
                trailing: Icon(Icons.open_in_new_rounded, size: 20, color: muted),
                onTap: () => _open(sourceUrl),
              ),
            ),
          ),
          const SizedBox(height: 12),
          UpdateCard(always: true),
          ListenableBuilder(
            listenable: AppUpdate.instance,
            builder: (context, _) => AppUpdate.instance.version.isEmpty
                ? UpdateSwitch(padding: const EdgeInsets.symmetric(horizontal: 20))
                : const SizedBox.shrink(),
          ),
          const _Heading('Help'),
          ListTile(
            key: const ValueKey('whats-new'),
            leading: const Icon(Icons.auto_stories_outlined),
            title: const Text("What's new"),
            subtitle: const Text('Every version and what changed in it'),
            trailing: Text(appVersion, style: theme.textTheme.bodySmall),
            onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const WhatsNewScreen())),
          ),
          ListTile(
            leading: const Icon(Icons.menu_book_outlined),
            title: const Text('Guide'),
            subtitle: const Text('How everything works, step by step'),
            onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const GuideScreen())),
          ),
          ListTile(
            leading: const Icon(Icons.bug_report_outlined),
            title: const Text('Report a problem'),
            subtitle: const Text('Opens GitHub. Settings → Logs has a log to add to it'),
            trailing: Icon(Icons.open_in_new_rounded, size: 20, color: muted),
            onTap: () => _open(reportUrl),
          ),
          const _Heading('Legal'),
          ListTile(
            leading: const Icon(Icons.gavel_outlined),
            title: const Text('Licences'),
            subtitle: const Text('Fonts, ingredient pictures and nutrition data'),
            onTap: () => showLicensePage(context: context, applicationName: 'Dishstash', applicationVersion: appVersion),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(24, 28, 24, 0),
            child: Text(
              _serverVersion.isEmpty ? 'App $appVersion' : 'App $appVersion\nServer $_serverVersion',
              key: const ValueKey('versions'),
              textAlign: TextAlign.center,
              style: theme.textTheme.bodySmall,
            ),
          ),
        ],
      ),
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 24, 20, 4),
      child: Text(text, style: Theme.of(context).textTheme.titleMedium?.copyWith(color: Palette.saffron)),
    );
  }
}
