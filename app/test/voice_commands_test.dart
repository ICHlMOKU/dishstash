import 'package:dishstash/util/voice_commands.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('what a cook says', () {
    expect(commandIn('Next'), VoiceCommand.next);
    expect(commandIn('ok, next step please'), VoiceCommand.next);
    expect(commandIn('go back'), VoiceCommand.back);
    expect(commandIn('say again'), VoiceCommand.repeat);
    expect(commandIn('start the timer'), VoiceCommand.timer);
    expect(commandIn('ingredients'), VoiceCommand.ingredients);
    expect(commandIn('stop'), VoiceCommand.stop);
    expect(commandIn('بعدی'), VoiceCommand.next);
    expect(commandIn('برو قبلی'), VoiceCommand.back);
    expect(commandIn('دوباره بگو'), VoiceCommand.repeat);
  });

  test('talking in the kitchen turns no pages', () {
    expect(commandIn('put the next tray in the oven'), isNull);
    expect(commandIn("I'll be back soon"), isNull);
    expect(commandIn('stop touching that'), isNull);
    expect(commandIn(''), isNull);
  });
}
