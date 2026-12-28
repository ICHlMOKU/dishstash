import 'package:dishstash/native.dart';
import 'package:dishstash/util/step_voice.dart';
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

  test('what the phone writes down when it mishears a command on its own', () {
    expect(commandIn('necks'), VoiceCommand.next);
    expect(commandIn('connect'), VoiceCommand.next);
    expect(commandIn('back back'), VoiceCommand.back);
    expect(commandIn('stop the timer'), VoiceCommand.stopTimer);
    expect(commandIn('connect the hose'), isNull);
  });

  const step = 'Grill for 10 minutes, then turn and repeat on the other side';

  test('a command said over the reading voice', () {
    expect(commandOver('grill for 10 minutes then turn next', step), VoiceCommand.next);
    expect(commandOver('grill for 10 minutes then turn and repeat', step), isNull, reason: 'the step says that itself');
    final ear = VoiceEar();
    expect(ear.take(const Heard(1, ['repeat'], finished: true), reading: step), isNull, reason: 'the phone hearing itself');
    expect(ear.take(const Heard(1, ['next'], finished: false), reading: step)?.$1, VoiceCommand.next, reason: 'at the first word');
    expect(ear.take(const Heard(1, ['next next'], finished: true)), isNull, reason: 'one command turns one page');
    expect(ear.take(const Heard(2, ['next'], finished: true))?.$1, VoiceCommand.next);
  });

  test('the second guess counts once the phone is sure', () {
    final ear = VoiceEar();
    expect(ear.take(const Heard(1, ['mexico', 'next'], finished: false)), isNull);
    expect(ear.take(const Heard(1, ['mexico', 'next'], finished: true))?.$1, VoiceCommand.next);
    expect(ear.take(const Heard(2, ['timer'], finished: false)), isNull, reason: 'a time may follow');
    expect(ear.take(const Heard(2, ['timer'], finished: true))?.$1, VoiceCommand.timer);
  });

  test('a timer with its time, in one go', () {
    expect(timerIn('timer ten minutes'), const Duration(minutes: 10));
    expect(timerIn('set a timer for twenty five minutes'), const Duration(minutes: 25));
    expect(timerIn('set a 5 minute timer please'), const Duration(minutes: 5));
    expect(timerIn('تایمر بیست دقیقه'), const Duration(minutes: 20));
    expect(timerIn('then turn timer 3 minutes', reading: step), const Duration(minutes: 3));
    expect(timerIn('timer'), isNull);
    expect(timerIn('my timer broke 3 weeks ago'), isNull);
  });

  test('when there is no AI voice at all, and when it only failed', () {
    expect(noVoice(503, 'No AI with a voice is switched on. ChatGPT and Google Gemini have one.'), isTrue);
    expect(noVoice(503, 'None of the AIs that are switched on has a voice. ChatGPT and Google Gemini do.'), isTrue);
    expect(noVoice(404), isTrue);
    expect(noVoice(405), isTrue);
    expect(noVoice(503, 'the reading timed out'), isFalse);
    expect(noVoice(429, "Today's AI limit (3) is used up."), isFalse);
    expect(noVoice(500), isFalse);
  });

  test('after "ask" a command is still a command', () {
    expect(followUp('can I use cream instead'), 'can I use cream instead');
    expect(followUp('go back'), isNull);
    expect(followUp('next step please'), isNull);
    expect(followUp('stop listening'), isNull);
    expect(followUp('cancel the timer'), isNull);
    expect(followUp('timer five minutes'), isNull);
    expect(followUp('how long do I wait before the next step'), 'how long do I wait before the next step');
    expect(followUp('what do you want to know', reading: 'What do you want to know?'), isNull);
    expect(followUp('yes'), isNull);
  });

  test('a question, in one go or after "ask"', () {
    expect(questionIn('ask can I use yogurt instead of cream'), 'can i use yogurt instead of cream');
    expect(questionIn('ok, question: how do I know it is done?'), 'how do i know it is done');
    expect(questionIn('سوال به جای خامه چی بریزم'), 'به جای خامه چی بریزم');
    expect(questionIn('then turn ask how hot should it be', reading: step), 'how hot should it be');
    expect(questionIn('ask'), isNull);
    expect(questionIn('ask a question'), isNull);
    expect(questionIn('did you ask your brother about it'), isNull);
    expect(questionIn('ask how hot', reading: 'Ask your butcher to cut it'), isNull);
    expect(commandIn('I have a question'), VoiceCommand.ask);
  });
}
