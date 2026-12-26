import 'package:dishstash/util/step_times.dart';
import 'package:flutter_test/flutter_test.dart';

List<int> _seconds(String step) => [for (final t in timesIn(step)) t.duration.inSeconds];

void main() {
  test('times in a step, in English', () {
    expect(_seconds('Grill for 10 to 12 minutes, turning often'), [600]);
    expect(_seconds('Simmer for 1 hour 30 minutes.'), [5400]);
    expect(_seconds('Bake 1½ hours, or 1 1/2 hours in a small oven'), [5400]);
    expect(_seconds('Rest half an hour'), [1800]);
    expect(_seconds('Boil 45 seconds, then fry 2-3 min'), [45, 120]);
    expect(_seconds('After a 20-minute rest, knead'), [1200]);
  });

  test('times in Persian and Arabic', () {
    expect(_seconds('۲۰ دقیقه بپزید'), [1200]);
    expect(_seconds('۱۰ تا ۱۵ دقیقه'), [600]);
    expect(_seconds('یک ساعت و ۳۰ دقیقه'), [5400]);
    expect(_seconds('نیم ساعت استراحت دهید'), [1800]);
    expect(_seconds('اطبخ ١٥ دقيقة'), [900]);
  });

  test('amounts and temperatures are not times', () {
    expect(_seconds('Add 2 tomatoes and 3 onions, heat to 180°C'), isEmpty);
    expect(_seconds('Cut into 4 pieces about 2 cm wide'), isEmpty);
  });

  test('how times are written', () {
    expect(shortTime(const Duration(minutes: 90)), '1 h 30 min');
    expect(shortTime(const Duration(seconds: 45)), '45 s');
    expect(clock(const Duration(minutes: 19, seconds: 5)), '19:05');
    expect(clock(const Duration(hours: 1, minutes: 2, seconds: 3)), '1:02:03');
  });

  test('times said or written in words', () {
    expect(_seconds('Simmer for twenty five minutes'), [1500]);
    expect(_seconds('Rest an hour and a half'), [5400]);
    expect(_seconds('بیست و پنج دقیقه بپزید'), [1500]);
    expect(spokenTime('ten'), const Duration(minutes: 10));
    expect(spokenTime('5'), const Duration(minutes: 5));
    expect(spokenTime('half an hour'), const Duration(minutes: 30));
    expect(spokenTime('یک ساعت و نیم'), const Duration(minutes: 90));
    expect(spokenTime('ده دقیقه'), const Duration(minutes: 10));
    expect(spokenTime('I have no idea'), isNull);
    expect(timeInWords(const Duration(minutes: 90)), '1 hour 30 minutes');
    expect(timeInWords(const Duration(minutes: 90), persian: true), '1 ساعت و 30 دقیقه');
  });
}
