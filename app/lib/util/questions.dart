/// Questions while cooking, answered by the server's AI with the recipe as it is on the screen in front of it.
library;

import 'package:flutter/foundation.dart';

import '../api/api.dart';

class Asked {
  Asked(this.question);

  final String question;

  /// Null while the AI is thinking.
  String? answer;
  bool failed = false;
}

class Questions extends ChangeNotifier {
  Questions(this._api, this._recipeId, this._shown);

  final Api _api;
  final int _recipeId;

  /// The step, the steps and the ingredients with the amounts shown now.
  final Map<String, dynamic> Function() _shown;
  final List<Asked> said = [];
  bool _gone = false;

  bool get waiting => said.any((one) => one.answer == null);

  /// What to show or say: the answer, or why there is none.
  Future<String> ask(String question) async {
    final before = [
      for (final one in said)
        if (one.answer != null && !one.failed) {'question': one.question, 'answer': one.answer},
    ];
    final mine = Asked(question);
    said.add(mine);
    notifyListeners();
    String answer;
    try {
      final data = await _api.post('/api/recipes/$_recipeId/ask', {
        ..._shown(),
        'question': question,
        'before': before.length > 4 ? before.sublist(before.length - 4) : before,
      }) as Map;
      answer = '${data['answer']}';
    } catch (e) {
      mine.failed = true;
      answer = e is ApiException ? (e.status == 404 || e.status == 405 ? 'Your Dishstash server needs an update for this.' : e.message) : "That didn't work. Try again.";
    }
    mine.answer = answer;
    if (!_gone) notifyListeners();
    return answer;
  }

  @override
  void dispose() {
    _gone = true;
    super.dispose();
  }
}
