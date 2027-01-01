import 'package:material_ui/material_ui.dart';

import '../native.dart';
import '../theme.dart';
import '../util/wrist.dart';
import 'common.dart';

/// Settings of this phone alone: the Home Screen widget, and the steps on a watch.
class PhoneTiles extends StatefulWidget {
  const PhoneTiles({super.key});

  @override
  State<PhoneTiles> createState() => _PhoneTilesState();
}

class _PhoneTilesState extends State<PhoneTiles> {
  bool _watch = false;
  bool _widget = false;

  @override
  void initState() {
    super.initState();
    _look();
  }

  Future<void> _look() async {
    final watch = await Wrist.ready();
    final widget = await Native.canAddWidget();
    if (!mounted) return;
    setState(() {
      _watch = watch;
      _widget = widget;
    });
  }

  Future<void> _switch(bool on) async {
    final took = await Wrist.want(on);
    if (!mounted) return;
    if (!took) showMessage(context, "Your phone doesn't let Dishstash show notifications. Allow them in the phone's settings.");
    await _look();
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 4),
          child: Text('This phone', style: Theme.of(context).textTheme.titleMedium?.copyWith(color: Palette.saffron)),
        ),
        ListTile(
          key: const ValueKey('widget'),
          leading: const Icon(Icons.widgets_outlined),
          title: const Text('Home Screen widget'),
          subtitle: Text(_widget
              ? "Tonight's dinner and your grocery list. Tap to add it."
              : "Tonight's dinner and your grocery list. Hold an empty spot on your Home Screen, tap Widgets, and pick Dishstash."),
          onTap: _widget ? () => Native.addWidget() : null,
        ),
        SwitchListTile(
          key: const ValueKey('watch'),
          secondary: const Icon(Icons.watch_outlined),
          value: _watch,
          onChanged: _switch,
          title: const Text('Cooking steps on your watch'),
          subtitle: const Text('The step you\'re at, with Next and its timer. Also in the phone\'s notifications.'),
        ),
      ],
    );
  }
}
