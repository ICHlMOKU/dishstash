import 'package:material_ui/material_ui.dart';

import '../native.dart';
import '../state/app_state.dart';
import '../util/app_log.dart';
import 'common.dart';

/// Gets a page made for paper from the server and opens the phone's own print window, which can also save it as a PDF.
/// With [body] it is asked for with what is on the screen; a folder is asked for as it is.
Future<void> printPage(BuildContext context, String path, [Map<String, dynamic>? body]) async {
  final state = AppScope.read(context);
  try {
    final paper = await (body == null ? state.api.get(path) : state.api.post(path, body)) as Map;
    final opened = await Native.printPage('${paper['title']}', '${paper['html']}', state.server ?? '');
    AppLog.info(opened ? 'Opened the print window' : "This phone can't print", details: '${paper['title']}');
    if (!opened && context.mounted) showMessage(context, "This phone can't print or save a PDF.");
  } catch (e) {
    if (context.mounted) showError(context, e);
  }
}
