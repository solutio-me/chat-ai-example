import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/automation/automation_ids.dart';
import '../../../../core/di/core_providers.dart';
import '../../../../core/domain/appointment_card.dart';
import '../../../../core/l10n/app_strings.dart';
import '../../../../core/theme/app_palette.dart';
import '../../../../core/theme/app_spacing.dart';

/// The "Booking confirmed" card shown in the conversation after
/// `book_appointment` succeeds: service, day and time, price.
class AppointmentConfirmationCard extends ConsumerWidget {
  /// Creates the card for [card].
  const AppointmentConfirmationCard({
    required this.card,
    required this.maxWidth,
    super.key,
  });

  final AppointmentCard card;

  /// Widest the card may grow.
  final double maxWidth;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final theme = Theme.of(context);
    final strings = AppStrings.of(context);
    final wall = ref.watch(businessTimeProvider).wall(card.startAt);
    final when = strings.dayAndTime(wall);
    final price = strings.usd(card.priceUsd);
    final id = AutomationIds.appointmentCard(card.confirmationId);

    return Align(
      alignment: Alignment.centerLeft,
      child: Semantics(
        identifier: id,
        container: true,
        label: strings.bookingConfirmedFor(
          card.customerName,
          card.service,
          when,
          price,
        ),
        excludeSemantics: true,
        child: ConstrainedBox(
          key: ValueKey(id),
          constraints: BoxConstraints(maxWidth: maxWidth),
          child: Card(
            clipBehavior: Clip.antiAlias,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                ColoredBox(
                  color: AppPalette.slate,
                  child: Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: AppSpacing.lg,
                      vertical: AppSpacing.md,
                    ),
                    child: Row(
                      children: [
                        const Icon(
                          Icons.check_circle,
                          color: AppPalette.brass,
                          size: 22,
                        ),
                        const SizedBox(width: AppSpacing.sm),
                        Expanded(
                          child: Text(
                            strings.bookingConfirmed,
                            style: theme.textTheme.titleMedium?.copyWith(
                              color: Colors.white,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.all(AppSpacing.lg),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _Row(
                        icon: Icons.content_cut,
                        label: strings.serviceLabel,
                        value: card.service,
                      ),
                      const SizedBox(height: AppSpacing.md),
                      _Row(
                        icon: Icons.event,
                        label: strings.whenLabel,
                        value: when,
                      ),
                      const SizedBox(height: AppSpacing.md),
                      _Row(
                        icon: Icons.sell_outlined,
                        label: strings.priceLabel,
                        value: price,
                      ),
                      const SizedBox(height: AppSpacing.md),
                      Text(
                        card.customerName,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _Row extends StatelessWidget {
  const _Row({required this.icon, required this.label, required this.value});

  final IconData icon;
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 20, color: theme.colorScheme.onSurfaceVariant),
        const SizedBox(width: AppSpacing.md),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                label,
                style: theme.textTheme.labelLarge?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
              Text(
                value,
                style: theme.textTheme.bodyLarge?.copyWith(
                  fontSize: 18,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
