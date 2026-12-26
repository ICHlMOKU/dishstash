import 'package:material_ui/material_ui.dart';

import '../theme.dart';

/// A handle at the right edge of a long list: drag it to get anywhere at once. [label] says where that is, such as the
/// first letter of the name there. It only shows when the list is several screens long.
class QuickScroll extends StatefulWidget {
  const QuickScroll({super.key, required this.builder, this.label});

  /// Builds the list, which has to use this controller.
  final Widget Function(ScrollController controller) builder;

  /// From how far down (0 to 1) to what to show beside the handle.
  final String Function(double part)? label;

  @override
  State<QuickScroll> createState() => _QuickScrollState();
}

class _QuickScrollState extends State<QuickScroll> {
  static const _handle = 56.0;

  final _controller = ScrollController();
  bool _long = false;
  bool _dragging = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  double get _part {
    if (!_controller.hasClients || !_controller.position.hasContentDimensions) return 0;
    final most = _controller.position.maxScrollExtent;
    return most <= 0 ? 0 : (_controller.offset / most).clamp(0.0, 1.0);
  }

  void _drag(double by, double room) {
    if (!_controller.hasClients || room <= 0) return;
    _controller.jumpTo((_part + by / room).clamp(0.0, 1.0) * _controller.position.maxScrollExtent);
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final padding = MediaQuery.paddingOf(context);
    return LayoutBuilder(
      builder: (context, box) {
        final top = padding.top + 8;
        final room = box.maxHeight - top - padding.bottom - 8 - _handle;
        return Stack(
          children: [
            NotificationListener<ScrollMetricsNotification>(
              onNotification: (changed) {
                final metrics = changed.metrics;
                if (metrics.axis == Axis.vertical && changed.depth == 0) {
                  final long = metrics.maxScrollExtent > metrics.viewportDimension * 2;
                  if (long != _long && mounted) setState(() => _long = long);
                }
                return false;
              },
              child: widget.builder(_controller),
            ),
            if (_long)
              ListenableBuilder(
                listenable: _controller,
                builder: (context, _) {
                  final text = _dragging ? widget.label?.call(_part) ?? '' : '';
                  return Positioned(
                    top: top + _part * room,
                    right: 0,
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        if (text.isNotEmpty)
                          Container(
                            width: 64,
                            height: _handle,
                            alignment: Alignment.center,
                            decoration: BoxDecoration(color: Palette.saffron, borderRadius: BorderRadius.circular(20)),
                            child: Text(text, style: Theme.of(context).textTheme.headlineSmall?.copyWith(color: Palette.onSaffron)),
                          ),
                        GestureDetector(
                          key: const ValueKey('quick-scroll'),
                          behavior: HitTestBehavior.opaque,
                          onVerticalDragStart: (_) => setState(() => _dragging = true),
                          onVerticalDragUpdate: (moved) => _drag(moved.delta.dy, room),
                          onVerticalDragEnd: (_) => setState(() => _dragging = false),
                          onVerticalDragCancel: () => setState(() => _dragging = false),
                          child: Container(
                            width: 32,
                            height: _handle,
                            alignment: Alignment.centerRight,
                            padding: const EdgeInsets.only(right: 5),
                            child: Container(
                              width: _dragging ? 8 : 5,
                              height: _handle - 8,
                              decoration: BoxDecoration(
                                color: _dragging ? Palette.saffron : scheme.onSurfaceVariant.withValues(alpha: 0.55),
                                borderRadius: BorderRadius.circular(4),
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  );
                },
              ),
          ],
        );
      },
    );
  }
}
