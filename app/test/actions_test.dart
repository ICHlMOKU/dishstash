import 'package:dishstash/util/actions.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('each change is said in plain words, reading is not logged', () {
    expect(describeAction('GET /api/recipes'), isNull);
    expect(describeAction('POST /api/recipes'), 'Wrote a new recipe');
    expect(describeAction('PUT /api/recipes/7'), 'Edited recipe 7');
    expect(describeAction('DELETE /api/recipes/7/video'), 'Removed the video of recipe 7');
    expect(describeAction('DELETE /api/folders/4/recipes/12'), 'Took recipe 12 out of folder 4');
    expect(describeAction('POST /api/settings/ai/gemini/test'), 'Tested Google Gemini: working, saved and switched on');
    expect(describeAction('PUT /api/users/3/limits'), 'Changed the limits and AI switch for person 3');
    expect(describeAction('POST /api/storage/test'), 'Connected cloud storage (test file written, read back and deleted)');
    expect(describeAction('POST /api/settings/login/tiktok'), 'Signed the server in to TikTok');
    expect(describeAction('POST /api/something/new'), 'POST /api/something/new');
  });
}
