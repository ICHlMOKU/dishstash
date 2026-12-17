import 'package:material_ui/material_ui.dart';

/// Colours and type for Dishstash: herb-green ink, saffron for the main action, sage for quiet surfaces.
class Palette {
  static const saffron = Color(0xFFE39B12);
  static const onSaffron = Color(0xFF1E1608);
  static const pomegranate = Color(0xFFB0263F);
  static const pistachio = Color(0xFF7E9A45);

  static const inkLight = Color(0xFF1E2A24);
  static const paperLight = Color(0xFFFFFFFF);
  static const sageLight = Color(0xFFF1F4EE);
  static const lineLight = Color(0xFFE3E7E1);
  static const mutedLight = Color(0xFF5E6B64);

  static const inkDark = Color(0xFFE8EDE9);
  static const paperDark = Color(0xFF121815);
  static const sageDark = Color(0xFF1A221E);
  static const lineDark = Color(0xFF2A332E);
  static const mutedDark = Color(0xFF9AA79F);
}

const String titleFont = 'YoungSerif';

ThemeData buildTheme(Brightness brightness) {
  final dark = brightness == Brightness.dark;
  final ink = dark ? Palette.inkDark : Palette.inkLight;
  final paper = dark ? Palette.paperDark : Palette.paperLight;
  final sage = dark ? Palette.sageDark : Palette.sageLight;
  final line = dark ? Palette.lineDark : Palette.lineLight;
  final muted = dark ? Palette.mutedDark : Palette.mutedLight;

  final scheme = ColorScheme(
    brightness: brightness,
    primary: Palette.saffron,
    onPrimary: Palette.onSaffron,
    secondary: ink,
    onSecondary: paper,
    error: Palette.pomegranate,
    onError: Colors.white,
    surface: paper,
    onSurface: ink,
    onSurfaceVariant: muted,
    surfaceContainerLowest: paper,
    surfaceContainerLow: sage,
    surfaceContainer: sage,
    surfaceContainerHigh: sage,
    surfaceContainerHighest: line,
    outline: muted,
    outlineVariant: line,
    primaryContainer: dark ? const Color(0xFF3A2C10) : const Color(0xFFFBEBCB),
    onPrimaryContainer: dark ? const Color(0xFFF6D9A0) : const Color(0xFF4A3305),
    secondaryContainer: sage,
    onSecondaryContainer: ink,
  );

  final base = ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    brightness: brightness,
    scaffoldBackgroundColor: paper,
    canvasColor: paper,
    dividerColor: line,
    splashFactory: InkSparkle.splashFactory,
  );

  return base.copyWith(
    textTheme: base.textTheme.copyWith(
      displaySmall: TextStyle(fontFamily: titleFont, fontSize: 32, height: 1.12, color: ink),
      headlineMedium: TextStyle(fontFamily: titleFont, fontSize: 28, height: 1.15, color: ink),
      headlineSmall: TextStyle(fontFamily: titleFont, fontSize: 24, height: 1.2, color: ink),
      titleLarge: TextStyle(fontFamily: titleFont, fontSize: 21, height: 1.25, color: ink),
      // the rest keep the phone's own font (copyWith keeps the theme's font family)
      titleMedium: base.textTheme.titleMedium?.copyWith(fontSize: 16, fontWeight: FontWeight.w600, height: 1.3, color: ink),
      bodyLarge: base.textTheme.bodyLarge?.copyWith(fontSize: 16.5, height: 1.5, color: ink),
      bodyMedium: base.textTheme.bodyMedium?.copyWith(fontSize: 15, height: 1.45, color: ink),
      bodySmall: base.textTheme.bodySmall?.copyWith(fontSize: 13, height: 1.4, color: muted),
      labelLarge: base.textTheme.labelLarge?.copyWith(fontSize: 15, fontWeight: FontWeight.w600),
    ),
  );
}

/// Rounded text field look used across forms.
InputDecoration fieldDecoration(BuildContext context, {String? label, String? hint, Widget? prefix, Widget? suffix}) {
  final scheme = Theme.of(context).colorScheme;
  return InputDecoration(
    labelText: label,
    hintText: hint,
    prefixIcon: prefix,
    suffixIcon: suffix,
    filled: true,
    fillColor: scheme.surfaceContainerLow,
    contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
    border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide.none),
    enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide.none),
    focusedBorder: OutlineInputBorder(
      borderRadius: BorderRadius.circular(14),
      borderSide: const BorderSide(color: Palette.saffron, width: 2),
    ),
  );
}
