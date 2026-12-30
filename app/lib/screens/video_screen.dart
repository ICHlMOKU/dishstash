import 'package:material_ui/material_ui.dart';
import 'package:video_player/video_player.dart';

import '../api/models.dart';
import '../native.dart';
import '../state/app_state.dart';
import '../util/format.dart';
import '../widgets/common.dart';
import '../widgets/subtitles.dart';

/// Plays a saved post's video full screen: tap to pause or play, drag the bar to jump, close to go back.
/// With a [moment], only that bit plays, again and again, with the step it shows underneath.
class VideoScreen extends StatefulWidget {
  const VideoScreen({super.key, required this.recipeId, required this.url, this.moment, this.title = '', this.text = ''});

  final int recipeId;
  final String url;
  final Moment? moment;

  /// "Step 2", and what that step says.
  final String title;
  final String text;

  @override
  State<VideoScreen> createState() => _VideoScreenState();
}

class _VideoScreenState extends State<VideoScreen> {
  late final VideoPlayerController _video = VideoPlayerController.networkUrl(Uri.parse(widget.url));
  late final SubtitleTrack _subtitles = SubtitleTrack(AppScope.read(context).api, widget.recipeId);
  String? _error;

  /// The bit that repeats, until "Play on from here".
  late Moment? _only = widget.moment;
  bool _jumping = false;

  @override
  void initState() {
    super.initState();
    _video.addListener(_changed);
    _subtitles.addListener(_told);
    _subtitles.open();
    Native.keepScreenOn(true);
    _video.initialize().then((_) async {
      if (!mounted) return;
      if (_only != null) await _video.seekTo(_only!.from);
      if (!mounted) return;
      _video.setLooping(true);
      _video.play();
      setState(() {});
    }).catchError((Object error) {
      if (mounted) setState(() => _error = "The video couldn't be played. Check that your server is reachable.");
    });
  }

  void _told() {
    if (!mounted) return;
    final why = _subtitles.message;
    if (why.isNotEmpty) {
      _subtitles.message = '';
      showMessage(context, why);
    }
    setState(() {});
  }

  void _changed() {
    if (!mounted) return;
    final only = _only, value = _video.value;
    if (only != null && value.isPlaying && !_jumping) {
      // before it too: the video starts over when the bit is its end
      final before = value.position < only.from - const Duration(milliseconds: 1500);
      if (before || value.position >= only.to) {
        _jumping = true;
        _video.seekTo(only.from).whenComplete(() => _jumping = false);
      }
    }
    setState(() {});
  }

  @override
  void dispose() {
    _subtitles.dispose();
    _video.removeListener(_changed);
    _video.dispose();
    Native.keepScreenOn(false);
    super.dispose();
  }

  static const _shade = [Shadow(blurRadius: 10), Shadow(blurRadius: 3)];

  void _toggle() {
    _video.value.isPlaying ? _video.pause() : _video.play();
  }

  @override
  Widget build(BuildContext context) {
    final ready = _video.value.isInitialized;
    return Scaffold(
      backgroundColor: Colors.black,
      body: SafeArea(
        child: Stack(
          children: [
            Center(
              child: _error != null
                  ? Padding(
                      padding: const EdgeInsets.all(24),
                      child: Text(_error!, textAlign: TextAlign.center, style: const TextStyle(color: Colors.white)),
                    )
                  : !ready
                      ? const CircularProgressIndicator(color: Colors.white)
                      : GestureDetector(
                          onTap: _toggle,
                          child: AspectRatio(aspectRatio: _video.value.aspectRatio, child: VideoPlayer(_video)),
                        ),
            ),
            if (ready && !_video.value.isPlaying)
              Center(
                child: IgnorePointer(
                  child: Container(
                    padding: const EdgeInsets.all(14),
                    decoration: const BoxDecoration(color: Colors.black45, shape: BoxShape.circle),
                    child: const Icon(Icons.play_arrow, color: Colors.white, size: 48),
                  ),
                ),
              ),
            Positioned(
              top: 4,
              left: 4,
              child: IconButton(
                tooltip: 'Close',
                icon: const Icon(Icons.close, color: Colors.white),
                onPressed: () => Navigator.of(context).pop(),
              ),
            ),
            if (widget.title.isNotEmpty)
              Positioned(
                top: 16,
                left: 60,
                child: Text(widget.title, style: Theme.of(context).textTheme.titleLarge?.copyWith(color: Colors.white, shadows: _shade)),
              ),
            if (ready && _subtitles.available) Positioned(top: 8, right: 12, child: SubtitleButton(track: _subtitles)),
            Positioned(
              left: 16,
              right: 16,
              bottom: 16,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (ready) IgnorePointer(child: SubtitleWords(track: _subtitles, position: _video.value.position)),
                  if (_only != null) ...[
                    Text(
                      widget.text,
                      maxLines: 5,
                      overflow: TextOverflow.ellipsis,
                      textDirection: directionOf(widget.text),
                      style: Theme.of(context).textTheme.bodyLarge?.copyWith(color: Colors.white, shadows: _shade),
                    ),
                    if (ready) ...[
                      const SizedBox(height: 14),
                      FilledButton(
                        style: FilledButton.styleFrom(backgroundColor: Colors.white24, foregroundColor: Colors.white),
                        onPressed: () => setState(() => _only = null),
                        child: const Text('Play on from here'),
                      ),
                    ],
                  ] else if (ready)
                    VideoProgressIndicator(
                      _video,
                      allowScrubbing: true,
                      padding: const EdgeInsets.symmetric(vertical: 12),
                      colors: const VideoProgressColors(playedColor: Color(0xFFE39B12), bufferedColor: Colors.white38, backgroundColor: Colors.white12),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
