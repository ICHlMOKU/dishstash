import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../util/app_log.dart';
import '../util/changelog.dart';
import '../widgets/common.dart';

/// The changelog the build bundles into the app (a copy of the repository's CHANGELOG.md).
const String changelogAsset = 'assets/CHANGELOG.md';

/// Settings → Updates: whether what's new shows by itself after an update.
const String newsAfterUpdates = 'news_after_updates';

const String _releasesUrl = 'https://github.com/ICHlMOKU/dishstash/releases';

Future<List<ChangelogVersion>> _readChangelog(BuildContext context) => DefaultAssetBundle.of(context)
    // read as bytes and decoded here: loadString hands files over 50 KB to a background isolate
    .load(changelogAsset)
    .then((data) => parseChangelog(utf8.decode(data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes))));

/// After an update, once: what's new. Nothing on a phone where Dishstash itself is new.
Future<void> showWhatsNewOnce(BuildContext context, {String version = appVersion}) async {
  final usedBefore = AppScope.read(context).usedBefore;
  final prefs = await SharedPreferences.getInstance();
  final seen = prefs.getString('news_seen');
  if (seen == version || !context.mounted) return;
  final List<ChangelogVersion> news;
  try {
    news = changesSince(await _readChangelog(context), seen, version);
  } catch (e) {
    AppLog.warning("What's new: couldn't read the changelog: $e");
    return;
  }
  await prefs.setString('news_seen', version);
  if (news.isEmpty || (seen == null && !usedBefore) || !(prefs.getBool(newsAfterUpdates) ?? true) || !context.mounted) return;
  await openSheet<void>(context, (_) => _NewsSheet(news));
}

class _NewsSheet extends StatelessWidget {
  const _NewsSheet(this.versions);

  final List<ChangelogVersion> versions;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.8),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(padding: const EdgeInsets.fromLTRB(20, 0, 20, 12), child: Text("What's new", style: theme.textTheme.headlineSmall)),
            Flexible(
              child: ListView.separated(
                shrinkWrap: true,
                padding: const EdgeInsets.symmetric(horizontal: 16),
                itemCount: versions.length,
                separatorBuilder: (_, _) => const SizedBox(height: 12),
                itemBuilder: (context, index) => _VersionCard(versions[index]),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
              child: Row(
                children: [
                  Expanded(
                    child: OutlinedButton(
                      onPressed: () {
                        final navigator = Navigator.of(context)..pop();
                        navigator.push(MaterialPageRoute<void>(builder: (_) => const WhatsNewScreen()));
                      },
                      child: const Text('All versions'),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(child: FilledButton(onPressed: () => Navigator.pop(context), child: const Text('Got it'))),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// About → What's new: every version, newest first, with what was added, changed and fixed.
class WhatsNewScreen extends StatefulWidget {
  const WhatsNewScreen({super.key});

  @override
  State<WhatsNewScreen> createState() => _WhatsNewScreenState();
}

class _WhatsNewScreenState extends State<WhatsNewScreen> {
  Future<List<ChangelogVersion>>? _versions;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _versions ??= _readChangelog(context);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text("What's new", style: theme.textTheme.titleLarge)),
      body: FutureBuilder<List<ChangelogVersion>>(
        future: _versions,
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          final versions = snapshot.data ?? const <ChangelogVersion>[];
          if (versions.isEmpty) {
            if (snapshot.hasError) AppLog.warning("What's new: couldn't read the changelog: ${snapshot.error}");
            return Center(
              child: EmptyState(
                icon: Icons.auto_stories_outlined,
                title: "Couldn't load the list",
                message: 'Every version and what changed in it is also on the Releases page.',
                action: FilledButton(onPressed: () => Native.openUrl(_releasesUrl), child: const Text('Open Releases')),
              ),
            );
          }
          return ListView.separated(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 32),
            itemCount: versions.length,
            separatorBuilder: (_, _) => const SizedBox(height: 12),
            itemBuilder: (context, index) => _VersionCard(versions[index]),
          );
        },
      ),
    );
  }
}

class _VersionCard extends StatelessWidget {
  const _VersionCard(this.version);

  final ChangelogVersion version;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final muted = theme.colorScheme.onSurfaceVariant;
    final installed = version.version == appVersion;
    return Card(
      key: ValueKey('version-${version.version}'),
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 18, 20, 18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                Text(version.version, style: theme.textTheme.headlineSmall),
                if (installed) ...[
                  const SizedBox(width: 10),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
                    decoration: BoxDecoration(color: theme.colorScheme.primaryContainer, borderRadius: BorderRadius.circular(20)),
                    child: Text(
                      'This version',
                      style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onPrimaryContainer, fontWeight: FontWeight.w700),
                    ),
                  ),
                ],
                const Spacer(),
                if (version.date != null) Text(changelogDate(version.date!), style: theme.textTheme.bodySmall),
              ],
            ),
            if (version.intro.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(version.intro, style: theme.textTheme.bodyMedium?.copyWith(color: muted)),
            ],
            for (final group in version.groups) ...[
              const SizedBox(height: 14),
              if (group.title.isNotEmpty) ...[
                Text(group.title, style: theme.textTheme.titleSmall?.copyWith(color: theme.colorScheme.tertiary)),
                const SizedBox(height: 6),
              ],
              for (final item in group.items) _Item(item),
            ],
          ],
        ),
      ),
    );
  }
}

class _Item extends StatelessWidget {
  const _Item(this.item);

  final ChangelogItem item;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final style = theme.textTheme.bodyMedium;
    return Padding(
      padding: EdgeInsets.only(bottom: 8, left: item.nested ? 18 : 0),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 9, right: 12),
            child: Container(
              width: 6,
              height: 6,
              decoration: item.nested
                  ? BoxDecoration(border: Border.all(color: theme.colorScheme.primary, width: 1.5), shape: BoxShape.circle)
                  : BoxDecoration(color: theme.colorScheme.primary, shape: BoxShape.circle),
            ),
          ),
          Expanded(
            child: Text.rich(
              TextSpan(
                children: [
                  for (final run in changelogRuns(item.text))
                    TextSpan(text: run.text, style: run.bold ? const TextStyle(fontWeight: FontWeight.w700) : null),
                ],
              ),
              style: style,
            ),
          ),
        ],
      ),
    );
  }
}
