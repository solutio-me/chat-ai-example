/// Spacing scale and layout breakpoints.
abstract final class AppSpacing {
  static const double xs = 4;
  static const double sm = 8;
  static const double md = 12;
  static const double lg = 16;
  static const double xl = 24;
  static const double xxl = 32;

  /// Corner radius of bubbles and cards.
  static const double radius = 14;
}

/// Window widths where the layout changes.
abstract final class AppBreakpoints {
  /// From this width up, chat and staff panel sit side by side.
  static const double split = 900;
}
