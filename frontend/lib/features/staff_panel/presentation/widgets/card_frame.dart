import 'package:flutter/material.dart';

import '../../../../core/l10n/app_strings.dart';
import '../../../../core/theme/app_palette.dart';
import '../../../../core/theme/app_spacing.dart';
import 'staff_colors.dart';

/// The outline shared by handoff and booking cards: tinted, with a brass
/// border, while [fresh]; plain afterwards (the change is animated).
class CardFrame extends StatelessWidget {
  /// Creates the frame around [child].
  const CardFrame({required this.fresh, required this.child, super.key});

  /// Whether the card just arrived.
  final bool fresh;

  /// The card content.
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return AnimatedContainer(
      duration: const Duration(milliseconds: 600),
      curve: Curves.easeOut,
      padding: const EdgeInsets.all(AppSpacing.lg),
      decoration: BoxDecoration(
        color: fresh ? StaffColors.freshTint : AppPalette.surface,
        borderRadius: BorderRadius.circular(AppSpacing.radius),
        border: Border.all(
          color: fresh ? StaffColors.freshBorder : AppPalette.line,
          width: 2,
        ),
        boxShadow: [
          if (fresh)
            const BoxShadow(
              color: Color(0x33B07D2B),
              blurRadius: 16,
              offset: Offset(0, 4),
            ),
        ],
      ),
      child: child,
    );
  }
}

/// A small rounded label, such as the reason of a handoff or `New`.
class Pill extends StatelessWidget {
  /// Creates a pill with [text] on [background].
  const Pill({
    required this.text,
    required this.background,
    required this.foreground,
    this.icon,
    super.key,
  });

  /// The label.
  final String text;

  /// Fill color.
  final Color background;

  /// Text and icon color.
  final Color foreground;

  /// Optional leading icon.
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.sm + 2,
          vertical: AppSpacing.xs,
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (icon != null) ...[
              Icon(icon, size: 16, color: foreground),
              const SizedBox(width: AppSpacing.xs),
            ],
            Flexible(
              child: Text(
                text,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.labelLarge
                    ?.copyWith(color: foreground, fontWeight: FontWeight.w700),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// The `New` pill of a card that just arrived.
class NewPill extends StatelessWidget {
  /// Creates the pill.
  const NewPill({super.key});

  @override
  Widget build(BuildContext context) => Pill(
    text: AppStrings.of(context).newPill,
    background: StaffColors.freshPill,
    foreground: StaffColors.onFreshPill,
  );
}

/// An uppercase caption above a block of a card, such as `AGENT SUMMARY`.
class Caption extends StatelessWidget {
  /// Creates the caption.
  const Caption(this.text, {super.key});

  /// The caption text (shown uppercase).
  final String text;

  @override
  Widget build(BuildContext context) {
    return Text(
      text.toUpperCase(),
      style: Theme.of(context).textTheme.labelMedium?.copyWith(
        color: AppPalette.inkMuted,
        fontWeight: FontWeight.w700,
        letterSpacing: 0.8,
      ),
    );
  }
}
