import 'package:material_ui/material_ui.dart';
import 'package:video_player/video_player.dart';

import '../native.dart';

/// Plays a saved post's video full screen: tap to pause or play, drag the bar to jump, close to go back.
class VideoScreen extends StatefulWidget {
  const VideoScreen({super.key, required this.url});

  final String url;

  @override
  State<VideoScreen> createState() => _VideoScreenState();
}

class _VideoScreenState extends State<VideoScreen> {
  late final VideoPlayerController _video = VideoPlayerController.networkUrl(Uri.parse(widget.url));
  String? _error;

  @override
  void initState() {
    super.initState();
    _video.addListener(_changed);
    Native.keepScreenOn(true);
    _video.initialize().then((_) {
      if (!mounted) return;
      _video.setLooping(true);
      _video.play();
      setState(() {});
    }).catchError((Object error) {
      if (mounted) setState(() => _error = "The video couldn't be played. Check that your server is reachable.");
    });
  }

  void _changed() {
    if (mounted) setState(() {});
  }

  @override
  void dispose() {
    _video.removeListener(_changed);
    _video.dispose();
    Native.keepScreenOn(false);
    super.dispose();
  }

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
            if (ready)
              Positioned(
                left: 16,
                right: 16,
                bottom: 16,
                child: VideoProgressIndicator(
                  _video,
                  allowScrubbing: true,
                  padding: const EdgeInsets.symmetric(vertical: 12),
                  colors: const VideoProgressColors(playedColor: Color(0xFFE39B12), bufferedColor: Colors.white38, backgroundColor: Colors.white12),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
