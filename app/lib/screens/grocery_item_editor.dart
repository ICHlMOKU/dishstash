import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// Change an item's name, amount or aisle. Returns the changes, {'always': true} for something that is always at home,
/// or null when cancelled.
Future<Map<String, dynamic>?> editGroceryItem(BuildContext context, GroceryItem item, List<String> categories) {
  return openSheet<Map<String, dynamic>>(context, (_) => _ItemEditor(item: item, categories: categories));
}

class _ItemEditor extends StatefulWidget {
  const _ItemEditor({required this.item, required this.categories});

  final GroceryItem item;
  final List<String> categories;

  @override
  State<_ItemEditor> createState() => _ItemEditorState();
}

class _ItemEditorState extends State<_ItemEditor> {
  late final TextEditingController _name = TextEditingController(text: widget.item.name);
  late final TextEditingController _amount = TextEditingController(text: widget.item.amount);
  late String _category = widget.item.category;

  @override
  void dispose() {
    _name.dispose();
    _amount.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return SafeArea(
      child: Padding(
        padding: EdgeInsets.fromLTRB(20, 0, 20, 16 + MediaQuery.viewInsetsOf(context).bottom),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Edit item', style: theme.textTheme.headlineSmall),
              const SizedBox(height: 16),
              TextField(controller: _name, textCapitalization: TextCapitalization.sentences, decoration: fieldDecoration(context, label: 'Item')),
              const SizedBox(height: 12),
              TextField(controller: _amount, decoration: fieldDecoration(context, label: 'How much', hint: '2 cups')),
              const SizedBox(height: 16),
              Text('Aisle', style: theme.textTheme.titleMedium),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final category in widget.categories)
                    ChoiceChip(
                      label: Text(category),
                      selected: category == _category,
                      selectedColor: Palette.saffron,
                      labelStyle: TextStyle(color: category == _category ? Palette.onSaffron : theme.colorScheme.onSurface),
                      showCheckmark: false,
                      onSelected: (_) => setState(() => _category = category),
                    ),
                ],
              ),
              const SizedBox(height: 20),
              FilledButton(
                style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
                onPressed: () => Navigator.pop(context, {
                  'name': _name.text.trim(),
                  'amount': _amount.text.trim(),
                  'category': _category,
                }),
                child: const Text('Save'),
              ),
              const SizedBox(height: 6),
              Center(
                child: TextButton.icon(
                  key: const ValueKey('always-at-home'),
                  onPressed: () => Navigator.pop(context, {'always': true}),
                  icon: const Icon(Icons.home_outlined),
                  label: const Text('I always have this at home'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
