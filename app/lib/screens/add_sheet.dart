import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';

import '../api/api.dart';
import '../state/app_state.dart';
import '../util/format.dart';
import '../widgets/common.dart';
import 'recipe_edit_screen.dart';

/// "Add a recipe": paste a link, paste text, scan a page, or write it yourself.
/// When [folderId] is given, the new recipe also goes into that folder.
Future<void> showAddSheet(BuildContext context, {int? folderId}) async {
  final choice = await openSheet<String>(context, (sheet) {
    final theme = Theme.of(sheet);
    return SafeArea(
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Text('Add a recipe', style: theme.textTheme.headlineSmall),
            ),
            SheetOption(
              icon: Icons.link,
              label: 'Paste a link',
              detail: 'Instagram, TikTok, YouTube, Pinterest or any recipe website',
              onTap: () => Navigator.pop(sheet, 'link'),
            ),
            SheetOption(
              icon: Icons.notes,
              label: 'Paste recipe text',
              detail: 'From a message, a note or a caption',
              onTap: () => Navigator.pop(sheet, 'text'),
            ),
            SheetOption(
              icon: Icons.photo_camera_outlined,
              label: 'Scan with the camera',
              detail: 'A cookbook page or a recipe card',
              onTap: () => Navigator.pop(sheet, 'camera'),
            ),
            SheetOption(
              icon: Icons.photo_library_outlined,
              label: 'Scan from your photos',
              detail: 'Screenshots or photos of a recipe, up to 6 pages',
              onTap: () => Navigator.pop(sheet, 'gallery'),
            ),
            SheetOption(
              icon: Icons.edit_outlined,
              label: 'Write it yourself',
              onTap: () => Navigator.pop(sheet, 'manual'),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 16),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.ios_share, size: 18, color: theme.colorScheme.onSurfaceVariant),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      'Quicker: in Instagram, TikTok or Facebook, tap Share on a post and pick Dishstash.',
                      style: theme.textTheme.bodySmall,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  });
  if (choice == null || !context.mounted) return;
  final state = AppScope.read(context);
  try {
    switch (choice) {
      case 'link':
        final clip = await Clipboard.getData(Clipboard.kTextPlain);
        if (!context.mounted) return;
        var url = firstUrl(clip?.text ?? '');
        url ??= await askText(context, title: 'Paste a link', action: 'Save recipe', hint: 'https://…', keyboard: TextInputType.url);
        if (url == null) return;
        await state.importLink(url, folderId: folderId);
        if (context.mounted) showMessage(context, 'Saving the recipe…');
      case 'text':
        final text = await askText(context, title: 'Paste recipe text', action: 'Save recipe', hint: 'Paste the ingredients and method', maxLines: 12);
        if (text == null) return;
        await state.importText(text, folderId: folderId);
        if (context.mounted) showMessage(context, 'Reading the recipe…');
      case 'camera':
      case 'gallery':
        final picker = ImagePicker();
        final List<XFile> files;
        if (choice == 'camera') {
          final shot = await picker.pickImage(source: ImageSource.camera, maxWidth: 2400, imageQuality: 90);
          files = shot == null ? <XFile>[] : [shot];
        } else {
          files = await picker.pickMultiImage(maxWidth: 2400, imageQuality: 90);
        }
        if (files.isEmpty) return;
        final uploads = <UploadFile>[];
        for (final file in files.take(6)) {
          uploads.add(UploadFile(await file.readAsBytes(), file.name.isEmpty ? 'page.jpg' : file.name));
        }
        await state.importPhotos(uploads, folderId: folderId);
        if (context.mounted) showMessage(context, 'Reading the recipe from your photo…');
      case 'manual':
        await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => RecipeEditScreen(folderId: folderId)));
    }
  } catch (e) {
    if (context.mounted) showError(context, e);
  }
}
