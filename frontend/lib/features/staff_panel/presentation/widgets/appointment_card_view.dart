import 'package:flutter/material.dart';

import '../../../../core/domain/appointment_card.dart';
import '../../../../core/l10n/app_strings.dart';
import '../../../../core/theme/app_palette.dart';
import '../../../../core/theme/app_spacing.dart';
import '../../../../core/time/business_time.dart';
import '../staff_panel_ids.dart';
import 'card_frame.dart';
import 'staff_colors.dart';

/// One booking made by the agent: the proof that it really booked.
class AppointmentCardView extends StatelessWidget {
  /// Creates the card of [appointment].
  const AppointmentCardView({
    required this.appointment,
    required this.businessTime,
    this.fresh = false,
    super.key,
  });

  /// The booking shown.
  final AppointmentCard appointment;

  /// Wall clock of the business, to print the date and time.
  final BusinessTime businessTime;

  /// Whether the booking just arrived (highlighted).
  final bool fresh;

  bool get _cancelled => appointment.status == AppointmentStatus.cancelled;

  @override
  Widget build(BuildContext context) {
    final id = StaffPanelIds.appointmentCard(appointment.confirmationId);
    final textTheme = Theme.of(context).textTheme;
    final strings = AppStrings.of(context);
    final start = businessTime.wall(appointment.startAt);
    final when = strings.dayAndTime(start);
    final price = strings.usd(appointment.priceUsd);
    final minutes = appointment.duration.inMinutes;
    final statusLabel = _cancelled
        ? strings.statusCancelled
        : strings.statusConfirmed;
    final label = [
      if (fresh) strings.newBooking,
      strings.customerLine(appointment.customerName),
      strings.serviceLine(appointment.service, minutes),
      strings.whenLine(when),
      strings.priceLine(price),
      strings.statusLine(statusLabel),
    ].join(' ');

    return Semantics(
      identifier: id,
      container: true,
      label: label,
      child: ExcludeSemantics(
        child: CardFrame(
          key: ValueKey(id),
          fresh: fresh,
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _DateBlock(weekday: strings.weekdayShort(start), day: start.day),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Wrap(
                      spacing: AppSpacing.sm,
                      runSpacing: AppSpacing.xs,
                      children: [
                        Pill(
                          text: statusLabel,
                          icon: _cancelled
                              ? Icons.cancel_outlined
                              : Icons.check_circle_outline,
                          background: _cancelled
                              ? StaffColors.cancelledBackground
                              : StaffColors.confirmedBackground,
                          foreground: _cancelled
                              ? StaffColors.onCancelled
                              : StaffColors.onConfirmed,
                        ),
                        if (fresh) const NewPill(),
                      ],
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    Text(
                      appointment.customerName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: textTheme.titleLarge?.copyWith(fontSize: 20),
                    ),
                    const SizedBox(height: AppSpacing.xs),
                    Text(
                      strings.serviceAndMinutes(appointment.service, minutes),
                      style: textTheme.bodyLarge?.copyWith(
                        decoration: _cancelled
                            ? TextDecoration.lineThrough
                            : null,
                      ),
                    ),
                    Text(
                      when,
                      style: textTheme.bodyLarge?.copyWith(
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              Text(
                price,
                style: textTheme.headlineSmall?.copyWith(
                  fontWeight: FontWeight.w700,
                  color: AppPalette.ink,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _DateBlock extends StatelessWidget {
  const _DateBlock({required this.weekday, required this.day});

  final String weekday;
  final int day;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Container(
      width: 56,
      padding: const EdgeInsets.symmetric(vertical: AppSpacing.sm),
      decoration: BoxDecoration(
        color: AppPalette.slate,
        borderRadius: BorderRadius.circular(AppSpacing.sm + 2),
      ),
      child: Column(
        children: [
          Text(
            weekday,
            style: textTheme.labelMedium?.copyWith(
              color: Colors.white,
              fontWeight: FontWeight.w700,
              letterSpacing: 0.8,
            ),
          ),
          Text(
            '$day',
            style: textTheme.headlineSmall?.copyWith(
              color: Colors.white,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}
