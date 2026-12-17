import 'package:material_ui/material_ui.dart';

/// Colours and type for Dishstash.
/// Light is "market day": a pale sage page, white cards and deep herb ink.
/// Dark is "night kitchen": a deep green page with lifted green cards.
/// Saffron is the main action in both.
class Palette {
  static const saffron = Color(0xFFE39B12);
  static const saffronBright = Color(0xFFF0A824);
  static const onSaffron = Color(0xFF1E1608);
  static const pomegranate = Color(0xFFB0263F);
  static const pistachio = Color(0xFF7E9A45);
  static const leaf = Color(0xFF3F6B1F);

  static const pageLight = Color(0xFFF4F6F0);
  static const cardLight = Color(0xFFFFFFFF);
  static const sageLight = Color(0xFFE8EDE2);
  static const lineLight = Color(0xFFDDE3D6);
  static const inkLight = Color(0xFF16201C);
  static const mutedLight = Color(0xFF5C6A63);

  static const pageDark = Color(0xFF0F1E1B);
  static const cardDark = Color(0xFF1A2C28);
  static const sageDark = Color(0xFF243A35);
  static const lineDark = Color(0xFF2C433E);
  static const inkDark = Color(0xFFF3EEE4);
  static const mutedDark = Color(0xFFA9B8B0);
}

/// Headings: Bricolage Grotesque. Everything else: Plus Jakarta Sans.
/// Persian and Arabic letters, which neither has, are drawn in Vazirmatn.
const String titleFont = 'BricolageGrotesque';
const String bodyFont = 'PlusJakartaSans';
const List<String> fallbackFonts = ['Vazirmatn'];

ThemeData buildTheme(Brightness brightness) {
  final dark = brightness == Brightness.dark;
  final page = dark ? Palette.pageDark : Palette.pageLight;
  final card = dark ? Palette.cardDark : Palette.cardLight;
  final sage = dark ? Palette.sageDark : Palette.sageLight;
  final line = dark ? Palette.lineDark : Palette.lineLight;
  final ink = dark ? Palette.inkDark : Palette.inkLight;
  final muted = dark ? Palette.mutedDark : Palette.mutedLight;
  final accent = dark ? Palette.saffronBright : Palette.saffron;

  final scheme = ColorScheme(
    brightness: brightness,
    primary: accent,
    onPrimary: Palette.onSaffron,
    secondary: ink,
    onSecondary: page,
    tertiary: dark ? Palette.saffronBright : Palette.leaf,
    onTertiary: dark ? Palette.onSaffron : Colors.white,
    error: dark ? const Color(0xFFF07A8C) : Palette.pomegranate,
    onError: dark ? const Color(0xFF2A0710) : Colors.white,
    surface: page,
    onSurface: ink,
    onSurfaceVariant: muted,
    surfaceContainerLowest: card,
    surfaceContainerLow: sage,
    surfaceContainer: sage,
    surfaceContainerHigh: card,
    surfaceContainerHighest: line,
    surfaceTint: Colors.transparent,
    outline: muted,
    outlineVariant: line,
    primaryContainer: dark ? const Color(0xFF3D2E10) : const Color(0xFFFBEBCB),
    onPrimaryContainer: dark ? const Color(0xFFF6D9A0) : const Color(0xFF4A3305),
    secondaryContainer: sage,
    onSecondaryContainer: ink,
    inverseSurface: ink,
    onInverseSurface: page,
  );

  final base = ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    brightness: brightness,
    fontFamily: bodyFont,
    fontFamilyFallback: fallbackFonts,
    scaffoldBackgroundColor: page,
    canvasColor: page,
    dividerColor: line,
    splashFactory: InkSparkle.splashFactory,
  );

  TextStyle heading(TextStyle? from, double size, FontWeight weight, double height, double spacing) =>
      (from ?? const TextStyle()).copyWith(
        fontFamily: titleFont,
        fontFamilyFallback: fallbackFonts,
        fontSize: size,
        fontWeight: weight,
        height: height,
        letterSpacing: spacing,
        color: ink,
      );

  final text = base.textTheme;
  final textTheme = text.copyWith(
    displaySmall: heading(text.displaySmall, 34, FontWeight.w800, 1.05, -0.8),
    headlineMedium: heading(text.headlineMedium, 30, FontWeight.w800, 1.08, -0.6),
    headlineSmall: heading(text.headlineSmall, 24, FontWeight.w800, 1.15, -0.4),
    titleLarge: heading(text.titleLarge, 20, FontWeight.w700, 1.2, -0.2),
    titleMedium: text.titleMedium?.copyWith(fontSize: 16, fontWeight: FontWeight.w700, height: 1.3, color: ink),
    titleSmall: text.titleSmall?.copyWith(fontSize: 14, fontWeight: FontWeight.w700, height: 1.3, color: ink),
    bodyLarge: text.bodyLarge?.copyWith(fontSize: 16, height: 1.5, color: ink),
    bodyMedium: text.bodyMedium?.copyWith(fontSize: 15, height: 1.45, color: ink),
    bodySmall: text.bodySmall?.copyWith(fontSize: 13, height: 1.4, fontWeight: FontWeight.w500, color: muted),
    labelLarge: text.labelLarge?.copyWith(fontSize: 15, fontWeight: FontWeight.w700),
  );

  const buttonText = TextStyle(fontFamily: bodyFont, fontSize: 15, fontWeight: FontWeight.w700);

  return base.copyWith(
    textTheme: textTheme,
    appBarTheme: AppBarThemeData(
      backgroundColor: page,
      foregroundColor: ink,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
      titleTextStyle: textTheme.titleLarge,
    ),
    cardTheme: CardThemeData(
      color: card,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
    ),
    bottomSheetTheme: BottomSheetThemeData(
      backgroundColor: card,
      modalBackgroundColor: card,
      surfaceTintColor: Colors.transparent,
      dragHandleColor: line,
    ),
    dialogTheme: DialogThemeData(
      backgroundColor: card,
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(28)),
      titleTextStyle: textTheme.headlineSmall,
    ),
    popupMenuTheme: PopupMenuThemeData(
      color: card,
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
      textStyle: textTheme.bodyLarge,
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: ink,
      contentTextStyle: TextStyle(fontFamily: bodyFont, fontFamilyFallback: fallbackFonts, fontSize: 15, fontWeight: FontWeight.w600, color: page),
      actionTextColor: accent,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(64, 50),
        padding: const EdgeInsets.symmetric(horizontal: 22),
        shape: const StadiumBorder(),
        textStyle: buttonText,
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(64, 50),
        padding: const EdgeInsets.symmetric(horizontal: 22),
        shape: const StadiumBorder(),
        foregroundColor: ink,
        side: BorderSide(color: line, width: 1.5),
        textStyle: buttonText,
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(foregroundColor: dark ? accent : Palette.leaf, textStyle: buttonText),
    ),
    floatingActionButtonTheme: const FloatingActionButtonThemeData(
      backgroundColor: Palette.saffron,
      foregroundColor: Palette.onSaffron,
      elevation: 2,
      highlightElevation: 4,
      shape: StadiumBorder(),
      extendedTextStyle: buttonText,
    ),
    chipTheme: ChipThemeData(
      backgroundColor: sage,
      selectedColor: ink,
      secondarySelectedColor: ink,
      checkmarkColor: page,
      side: BorderSide.none,
      shape: const StadiumBorder(),
      labelStyle: TextStyle(fontFamily: bodyFont, fontFamilyFallback: fallbackFonts, fontSize: 14, fontWeight: FontWeight.w600, color: ink),
      secondaryLabelStyle: TextStyle(fontFamily: bodyFont, fontFamilyFallback: fallbackFonts, fontSize: 14, fontWeight: FontWeight.w600, color: page),
    ),
    dividerTheme: DividerThemeData(color: line, space: 1, thickness: 1),
    progressIndicatorTheme: ProgressIndicatorThemeData(color: accent),
    listTileTheme: ListTileThemeData(iconColor: ink, textColor: ink),
  );
}

/// The soft shadow under floating pieces (the search bar, cards, the menu bar) on the light page.
/// The dark page uses lighter cards instead, so it gets none.
List<BoxShadow> softShadow(BuildContext context, {double strength = 1}) {
  if (Theme.of(context).brightness == Brightness.dark) return const [];
  return [
    BoxShadow(color: Palette.inkLight.withValues(alpha: 0.07 * strength), blurRadius: 18, offset: const Offset(0, 6)),
  ];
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
    border: OutlineInputBorder(borderRadius: BorderRadius.circular(16), borderSide: BorderSide.none),
    enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(16), borderSide: BorderSide.none),
    focusedBorder: OutlineInputBorder(
      borderRadius: BorderRadius.circular(16),
      borderSide: BorderSide(color: scheme.primary, width: 2),
    ),
  );
}
