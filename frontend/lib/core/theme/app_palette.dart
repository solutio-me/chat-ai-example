import 'package:flutter/painting.dart';

/// Raw colors of the Barber House theme (a slate and brass barbershop look,
/// deliberately unlike any messaging app brand).
abstract final class AppPalette {
  /// Primary dark slate: header, customer bubbles, primary actions.
  static const slate = Color(0xFF26323F);

  /// Lighter slate for hover and secondary surfaces.
  static const slateSoft = Color(0xFF3A4857);

  /// Brass accent: brand mark, highlights.
  static const brass = Color(0xFFB07D2B);

  /// Warm paper background of the chat.
  static const paper = Color(0xFFF5F2ED);

  /// Card and agent bubble surface.
  static const surface = Color(0xFFFFFFFF);

  /// Main text color.
  static const ink = Color(0xFF1D2329);

  /// Secondary text color.
  static const inkMuted = Color(0xFF5C6670);

  /// Hairlines and dividers.
  static const line = Color(0xFFE2DDD5);

  /// Badge background and text.
  static const badgeBackground = Color(0xFFF4E6CB);
  static const badgeText = Color(0xFF6A4810);

  /// Inline error.
  static const error = Color(0xFFB3261E);
}
