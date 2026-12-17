import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../screens/recipe_screen.dart';
import '../state/app_state.dart';
import '../theme.dart';
import 'common.dart';

/// Cards for recipes being saved right now, ones that just finished, and ones that failed.
class ImportJobsStrip extends StatelessWidget {
  const ImportJobsStrip({super.key});

  @override
  Widget build(BuildContext context) {
    final jobs = AppScope.of(context).jobs;
    if (jobs.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
      child: Column(children: [for (final job in jobs) _JobCard(job: job)]),
    );
  }
}

class _JobCard extends StatelessWidget {
  const _JobCard({required this.job});

  final ImportJob job;

  String _label() {
    final input = job.input;
    final host = Uri.tryParse(input)?.host.replaceFirst('www.', '') ?? '';
    if (job.kind == 'url') {
      if (host.contains('instagram')) return 'Instagram post';
      if (host.contains('tiktok')) return 'TikTok video';
      if (host.contains('youtu')) return 'YouTube video';
      if (host.contains('pinterest') || host.contains('pin.it')) return 'Pinterest pin';
      if (host.contains('facebook') || host.contains('fb.watch')) return 'Facebook post';
      return host.isEmpty ? 'link' : host;
    }
    if (job.kind == 'photo') return input;
    return 'pasted text';
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final state = AppScope.read(context);
    final Color background;
    final Widget leading;
    final String title;
    final String detail;
    if (job.busy) {
      background = theme.colorScheme.surfaceContainerLowest;
      leading = const SizedBox(width: 24, height: 24, child: CircularProgressIndicator(strokeWidth: 2.5));
      title = 'Saving from ${_label()}…';
      detail = 'You can keep using the app.';
    } else if (job.failed) {
      background = Palette.pomegranate.withValues(alpha: 0.10);
      leading = const Icon(Icons.error_outline, color: Palette.pomegranate);
      title = "Couldn't save the ${_label()}";
      detail = job.message;
    } else {
      background = theme.colorScheme.primaryContainer;
      leading = SizedBox(
        width: 40,
        height: 40,
        child: ClipRRect(borderRadius: BorderRadius.circular(10), child: NetImage(job.recipe?.image)),
      );
      title = job.recipe?.title ?? 'Recipe saved';
      detail = job.message.isNotEmpty ? job.message : 'Saved. Tap to open.';
    }
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      decoration: BoxDecoration(color: background, borderRadius: BorderRadius.circular(16)),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: job.done && job.recipe != null
            ? () {
                state.dismissJob(job);
                Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeScreen(recipeId: job.recipe!.id)));
              }
            : null,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 10, 4, 10),
          child: Row(
            children: [
              leading,
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, maxLines: 2, overflow: TextOverflow.ellipsis, style: theme.textTheme.titleMedium),
                    if (detail.isNotEmpty) Text(detail, style: theme.textTheme.bodySmall),
                  ],
                ),
              ),
              if (job.failed && job.kind == 'url')
                IconButton(
                  tooltip: 'Try again',
                  icon: const Icon(Icons.refresh),
                  onPressed: () async {
                    await state.dismissJob(job);
                    try {
                      await state.importLink(job.input);
                    } catch (e) {
                      if (context.mounted) showError(context, e);
                    }
                  },
                ),
              if (!job.busy)
                IconButton(tooltip: 'Dismiss', icon: const Icon(Icons.close), onPressed: () => state.dismissJob(job)),
            ],
          ),
        ),
      ),
    );
  }
}
