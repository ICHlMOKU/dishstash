import 'package:material_ui/material_ui.dart';

import '../theme.dart';
import '../util/format.dart';

/// Pick a day (next three weeks) and a meal. Returns (day, slot).
class PlanDayPicker extends StatefulWidget {
  const PlanDayPicker({super.key, required this.title, this.initialDay, this.initialSlot = 'Dinner', this.action});

  final String title;
  final DateTime? initialDay;
  final String initialSlot;
  final String? action;

  @override
  State<PlanDayPicker> createState() => _PlanDayPickerState();
}

class _PlanDayPickerState extends State<PlanDayPicker> {
  late DateTime _day = widget.initialDay ?? dateOnly(DateTime.now());
  late String _slot = widget.initialSlot;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final today = dateOnly(DateTime.now());
    final first = widget.initialDay != null && widget.initialDay!.isBefore(today) ? dateOnly(widget.initialDay!) : today;
    final days = [for (var i = 0; i < 21; i++) first.add(Duration(days: i))];
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(widget.title, style: theme.textTheme.headlineSmall),
            const SizedBox(height: 16),
            SizedBox(
              height: 72,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount: days.length,
                separatorBuilder: (_, _) => const SizedBox(width: 8),
                itemBuilder: (context, index) {
                  final day = days[index];
                  final selected = day == _day;
                  return InkWell(
                    borderRadius: BorderRadius.circular(16),
                    onTap: () => setState(() => _day = day),
                    child: Container(
                      width: 62,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: selected ? Palette.saffron : theme.colorScheme.surfaceContainerLow,
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Text(day == today ? 'Today' : shortDayLabel(day).split(' ').first,
                              style: theme.textTheme.bodySmall?.copyWith(color: selected ? Palette.onSaffron : null)),
                          Text('${day.day}',
                              style: TextStyle(fontFamily: titleFont, fontWeight: FontWeight.w800, fontSize: 20, color: selected ? Palette.onSaffron : theme.colorScheme.onSurface)),
                        ],
                      ),
                    ),
                  );
                },
              ),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: SegmentedButton<String>(
                showSelectedIcon: false,
                segments: const [
                  ButtonSegment(value: 'Breakfast', label: Text('Breakfast')),
                  ButtonSegment(value: 'Lunch', label: Text('Lunch')),
                  ButtonSegment(value: 'Dinner', label: Text('Dinner')),
                  ButtonSegment(value: 'Snack', label: Text('Snack')),
                ],
                selected: {_slot},
                onSelectionChanged: (value) => setState(() => _slot = value.first),
              ),
            ),
            const SizedBox(height: 20),
            FilledButton(
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
              onPressed: () => Navigator.pop(context, (_day, _slot)),
              child: Text(widget.action ?? 'Add to ${dayLabel(_day)}'),
            ),
          ],
        ),
      ),
    );
  }
}
