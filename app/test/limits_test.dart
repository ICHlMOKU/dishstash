import 'package:dishstash/api/models.dart';
import 'package:dishstash/util/limits.dart';
import 'package:flutter_test/flutter_test.dart';

Member _person({bool admin = false, int? ai, int used = 0, int? mb, int bytes = 0}) => Member(
      id: 2,
      username: 'alex',
      displayName: 'Alex',
      isAdmin: admin,
      recipeCount: 0,
      isYou: false,
      aiDailyLimit: ai,
      aiUsedToday: used,
      storageLimitMb: mb,
      storageUsedBytes: bytes,
    );

void main() {
  test('room is said the way people say it', () {
    expect(formatBytes(0), '0 MB');
    expect(formatBytes(300 * 1024), '300 KB');
    expect(formatBytes(335544320), '320 MB');
    expect(formatBytes(1610612736), '1.5 GB');
    expect(formatBytes(1073741824), '1 GB');
    expect(formatLimitMb(500), '500 MB');
    expect(formatLimitMb(1024), '1 GB');
    expect(formatLimitMb(1536), '1.5 GB');
  });

  test('the usage line shows limits only where there are some', () {
    expect(usageLine(_person(ai: 50, used: 12, mb: 1024, bytes: 335544320)), '12 of 50 AI today  ·  320 MB of 1 GB');
    expect(usageLine(_person(used: 3, bytes: 0)), '3 AI today  ·  0 MB');
    expect(usageLine(_person(admin: true, ai: 5, used: 9, mb: 1, bytes: 1073741824)), '9 AI today  ·  1 GB');
    final own = Member(id: 3, username: 'omid', displayName: 'Omid', isAdmin: false, recipeCount: 0, isYou: false,
        aiDailyLimit: 5, aiUsedToday: 7, aiSource: 'own');
    expect(usageLine(own), '7 AI today (own keys)  ·  0 MB');
    final off = Member(id: 4, username: 'lina', displayName: 'Lina', isAdmin: false, recipeCount: 0, isYou: false,
        aiAllowed: false, storageUsedBytes: 335544320);
    expect(usageLine(off), 'Your AI off  ·  320 MB');
  });

  test('typed limits: empty is no limit, storage is in GB', () {
    expect(readAiLimit(''), isNull);
    expect(readAiLimit(' 50 '), 50);
    expect(readAiLimit('lots'), -1);
    expect(readAiLimit('-3'), -1);
    expect(readStorageLimitMb(''), isNull);
    expect(readStorageLimitMb('1'), 1024);
    expect(readStorageLimitMb('0,5'), 512);
    expect(readStorageLimitMb('big'), -1);
    expect(storageFieldText(null), '');
    expect(storageFieldText(1024), '1');
    expect(storageFieldText(512), '0.5');
    expect(storageFieldText(1536), '1.5');
  });

  test('a person from the server keeps their limits', () {
    final person = Member.fromJson({
      'id': 2, 'username': 'alex', 'display_name': 'Alex', 'is_admin': false, 'recipe_count': 4, 'is_you': false,
      'ai_daily_limit': 50, 'ai_used_today': 12, 'storage_limit_mb': null, 'storage_used_bytes': 2048,
    });
    expect(person.aiDailyLimit, 50);
    expect(person.aiUsedToday, 12);
    expect(person.storageLimitMb, isNull);
    expect(person.storageUsedBytes, 2048);
  });
}
