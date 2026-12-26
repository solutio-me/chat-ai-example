import 'package:flutter/material.dart';

import 'app_palette.dart';
import 'app_spacing.dart';
import 'chat_colors.dart';

/// The Barber House theme.
abstract final class AppTheme {
  /// Bundled font family (see `pubspec.yaml`). Using a bundled font as the
  /// default keeps the web build from fetching fallback fonts from a CDN.
  static const fontFamily = 'Inter';

  /// The light theme used everywhere in the demo.
  static ThemeData light() {
    final scheme = ColorScheme.fromSeed(seedColor: AppPalette.slate).copyWith(
      primary: AppPalette.slate,
      onPrimary: Colors.white,
      secondary: AppPalette.brass,
      onSecondary: Colors.white,
      surface: AppPalette.surface,
      onSurface: AppPalette.ink,
      onSurfaceVariant: AppPalette.inkMuted,
      outlineVariant: AppPalette.line,
      error: AppPalette.error,
    );

    final base = ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      fontFamily: fontFamily,
      scaffoldBackgroundColor: AppPalette.paper,
      extensions: const [ChatColors.light],
    );

    // Slightly larger than the defaults: the demo is recorded on video.
    final text = base.textTheme.apply(
      bodyColor: AppPalette.ink,
      displayColor: AppPalette.ink,
      fontFamily: fontFamily,
    );

    return base.copyWith(
      textTheme: text.copyWith(
        bodyLarge: text.bodyLarge?.copyWith(fontSize: 17, height: 1.4),
        bodyMedium: text.bodyMedium?.copyWith(fontSize: 15, height: 1.4),
        titleLarge: text.titleLarge?.copyWith(fontWeight: FontWeight.w700),
        titleMedium: text.titleMedium?.copyWith(fontWeight: FontWeight.w600),
      ),
      dividerTheme: const DividerThemeData(
        color: AppPalette.line,
        thickness: 1,
        space: 1,
      ),
      cardTheme: const CardThemeData(
        color: AppPalette.surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          side: BorderSide(color: AppPalette.line),
          borderRadius: BorderRadius.all(Radius.circular(AppSpacing.radius)),
        ),
      ),
      inputDecorationTheme: const InputDecorationTheme(
        filled: true,
        fillColor: AppPalette.surface,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.all(Radius.circular(24)),
          borderSide: BorderSide(color: AppPalette.line),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.all(Radius.circular(24)),
          borderSide: BorderSide(color: AppPalette.line),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.all(Radius.circular(24)),
          borderSide: BorderSide(color: AppPalette.slate, width: 1.5),
        ),
      ),
    );
  }
}
