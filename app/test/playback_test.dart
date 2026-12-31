import 'package:dishstash/util/playback.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  late Duration clock;
  late Playback it;
  setUp(() {
    clock = Duration.zero;
    it = Playback(() => clock);
  });

  Duration ms(int value) => Duration(milliseconds: value);

  /// Plays for [seconds] from [from], [speed] times as fast as it should, and says where it ended.
  int play(int seconds, {int from = 0, double speed = 1}) {
    for (var i = 0; i <= seconds * 10; i++) {
      it.take(position: ms(from + (i * 100 * speed).round()), playing: true, waiting: false);
      clock += ms(100);
    }
    return from + (seconds * 1000 * speed).round();
  }

  test('a video that runs as it should', () {
    clock = ms(900);
    it.ready();
    play(10);
    expect((it.played.inSeconds, it.took.inSeconds, it.waits), (10, 10, 0));
    expect(it.inWords, '10 s watched in 10 s · never waited for the server · the picture was there after 0.9 s');
  });

  test('one in slow motion', () {
    play(20, speed: 0.5);
    expect((it.played.inSeconds, it.took.inSeconds), (10, 20));
  });

  test('waiting for the server is counted apart, and so is a pause and a jump', () {
    final at = play(4);
    it.take(position: ms(at), playing: true, waiting: true);
    clock += ms(1500);
    it.take(position: ms(at), playing: true, waiting: true);
    clock += ms(500);
    play(4, from: at);
    it.take(position: ms(at), playing: false, waiting: false);
    clock += const Duration(minutes: 5);
    play(2, from: 200000);
    it.take(position: Duration.zero, playing: true, waiting: false); // it started over
    play(2);
    expect((it.waits, it.waited), (1, const Duration(seconds: 2)));
    expect((it.played.inSeconds, it.took.inSeconds), (12, 12));
  });

  test('the player saying twice where it is changes nothing', () {
    for (var i = 0; i < 100; i++) {
      it.take(position: ms(i ~/ 2 * 200), playing: true, waiting: false);
      clock += ms(100);
    }
    expect((it.played.inMilliseconds - it.took.inMilliseconds).abs(), lessThan(300));
  });
}
