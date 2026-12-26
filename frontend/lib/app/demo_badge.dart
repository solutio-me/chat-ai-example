import 'package:flutter/material.dart';

import '../core/automation/automation_ids.dart';
import '../core/theme/app_spacing.dart';
import '../core/theme/chat_colors.dart';

/// The fixed "demo with fictional data" badge, always visible in the header.
class DemoBadge extends StatelessWidget {
  /// Creates the badge.
  const DemoBadge({super.key});

  /// The exact badge text (also asserted by tests and the QA).
  static const text = 'demo with fictional data';

  @override
  Widget build(BuildContext context) {
    final colors = ChatColors.of(context);
    return Semantics(
      identifier: AutomationIds.demoBadge,
      container: true,
      label: text,
      child: ExcludeSemantics(
        child: DecoratedBox(
          key: const ValueKey(AutomationIds.demoBadge),
          decoration: BoxDecoration(
            color: colors.badgeBackground,
            borderRadius: BorderRadius.circular(999),
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.md,
              vertical: AppSpacing.xs + 2,
            ),
            child: Text(
              text,
              maxLines: 1,
              style: Theme.of(context).textTheme.labelLarge?.copyWith(
                color: colors.onBadge,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ),
      ),
    );
  }
}
