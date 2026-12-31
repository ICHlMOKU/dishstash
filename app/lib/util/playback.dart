/// How a video ran on this phone: how much of it was seen in how much time, and how often it stopped to wait for the
/// server. For the log, so "it was choppy" can be looked into.
class Playback {
  Playback(this._now);

  /// A clock that only goes forward.
  final Duration Function() _now;

  Duration played = Duration.zero;
  Duration took = Duration.zero;
  Duration waited = Duration.zero;
  Duration began = Duration.zero;
  int waits = 0;

  (Duration, Duration)? _last; // where the video was, and when
  Duration? _waitsSince;

  /// The first picture is there.
  void ready() => began = _now();

  void take({required Duration position, required bool playing, required bool waiting}) {
    final now = _now();
    if (playing && waiting) {
      if (_waitsSince == null) {
        _waitsSince = now;
        waits++;
      }
    } else if (_waitsSince case final since?) {
      waited += now - since;
      _waitsSince = null;
    }
    if (!playing || waiting) {
      _last = null;
      return;
    }
    final last = _last;
    if (last != null) {
      final (was, at) = last;
      final seen = position - was, passed = now - at;
      // the player says where it is a few times a second, sometimes twice the same
      if (seen == Duration.zero && passed < const Duration(seconds: 1)) return;
      // somebody jumped to another place, or it started over: that says nothing about how it runs
      if (!seen.isNegative && seen < passed * 2 + const Duration(milliseconds: 600)) {
        played += seen;
        took += passed;
      }
    }
    _last = (position, now);
  }

  static double _seconds(Duration time) => time.inMilliseconds / 1000;

  Map<String, dynamic> toJson() => {
        'played': _seconds(played),
        'took': _seconds(took),
        'waits': waits,
        'waited': _seconds(waited),
        'began': _seconds(began),
      };

  /// "42 s watched in 42 s · waited for the server 2 times, 1.8 s · the picture was there after 0.9 s"
  String get inWords => [
        '${played.inSeconds} s watched in ${took.inSeconds} s',
        waits == 0 ? 'never waited for the server' : 'waited for the server $waits time${waits == 1 ? '' : 's'}, ${_seconds(waited).toStringAsFixed(1)} s',
        if (began > Duration.zero) 'the picture was there after ${_seconds(began).toStringAsFixed(1)} s',
      ].join(' · ');
}
