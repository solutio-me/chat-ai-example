import 'package:flutter/material.dart';

import '../../../../core/domain/appointment_card.dart';
import '../../../../core/domain/handoff_card.dart';
import '../../../../core/l10n/app_strings.dart';
import '../../../../core/theme/app_palette.dart';
import '../../../../core/theme/app_spacing.dart';
import '../../../../core/time/business_time.dart';
import '../staff_panel_ids.dart';
import 'card_frame.dart';
import 'staff_colors.dart';

/// One handoff in Sam's queue: who, why, when, the summary written by the
/// agent and the context the staff member needs to decide.
class HandoffCardView extends StatelessWidget {
  /// Creates the card of [handoff].
  const HandoffCardView({
    required this.handoff,
    required this.businessTime,
    this.booking,
    this.fresh = false,
    super.key,
  });

  /// The handoff shown.
  final HandoffCard handoff;

  /// Wall clock of the business, to print times.
  final BusinessTime businessTime;

  /// The customer's booking, when they have one (context for the staff).
  ///
  /// Derived by the panel from the bookings list: the contract's
  /// `HandoffCard` carries no context of its own.
  final AppointmentCard? booking;

  /// Whether the handoff just arrived (highlighted).
  final bool fresh;

  /// Who the queue belongs to (a fictional staff member, not translated).
  static const assignee = 'Sam';

  String _bookingLine(AppStrings strings) {
    final booking = this.booking;
    if (booking == null) {
      return strings.noBookingOnFile;
    }
    final when = strings.dayAndTime(businessTime.wall(booking.startAt));
    return strings.bookedLine(booking.service, when);
  }

  @override
  Widget build(BuildContext context) {
    final id = StaffPanelIds.handoffCard(handoff.handoffId);
    final textTheme = Theme.of(context).textTheme;
    final (reasonBackground, reasonText) = StaffColors.reason(handoff.reason);
    final strings = AppStrings.of(context);
    final customer = handoff.customerName ?? strings.unnamedCustomer;
    final received = strings.time(businessTime.wall(handoff.createdAt));
    final reason = strings.reasonLabel(handoff.reason);
    final bookingLine = _bookingLine(strings);
    final semanticLabel = [
      if (fresh) strings.newHandoff,
      strings.handoffFor(assignee),
      strings.reasonLine(reason),
      strings.customerLine(customer),
      strings.receivedAt(received),
      strings.statusQueued,
      strings.agentSummaryLine(handoff.summary),
      strings.contextLine(bookingLine),
    ].join(' ');

    return Semantics(
      identifier: id,
      container: true,
      label: semanticLabel,
      child: ExcludeSemantics(
        child: CardFrame(
          key: ValueKey(id),
          fresh: fresh,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Wrap(
                      spacing: AppSpacing.sm,
                      runSpacing: AppSpacing.xs,
                      children: [
                        Pill(
                          text: reason,
                          icon: Icons.flag_outlined,
                          background: reasonBackground,
                          foreground: reasonText,
                        ),
                        if (fresh) const NewPill(),
                      ],
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Text(
                      received,
                      maxLines: 1,
                      style: textTheme.bodyMedium?.copyWith(
                        color: AppPalette.inkMuted,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.md),
              Text(
                customer,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: textTheme.titleLarge?.copyWith(fontSize: 21),
              ),
              const SizedBox(height: AppSpacing.xs),
              Row(
                children: [
                  const Icon(
                    Icons.schedule,
                    size: 16,
                    color: AppPalette.inkMuted,
                  ),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(
                    child: Text(
                      strings.queuedFor(assignee),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: textTheme.bodyMedium?.copyWith(
                        color: AppPalette.inkMuted,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.lg),
              Caption(strings.agentSummaryCaption),
              const SizedBox(height: AppSpacing.xs),
              Text(
                handoff.summary,
                style: textTheme.bodyLarge?.copyWith(
                  fontSize: 18,
                  color: AppPalette.ink,
                ),
              ),
              const SizedBox(height: AppSpacing.lg),
              DecoratedBox(
                decoration: BoxDecoration(
                  color: StaffColors.contextBackground,
                  borderRadius: BorderRadius.circular(AppSpacing.sm),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(AppSpacing.md),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Caption(strings.contextCaption),
                      const SizedBox(height: AppSpacing.xs),
                      _ContextLine(
                        icon: Icons.event_outlined,
                        text: bookingLine,
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ContextLine extends StatelessWidget {
  const _ContextLine({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.xs),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 2),
            child: Icon(icon, size: 18, color: AppPalette.inkMuted),
          ),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Text(
              text,
              style: Theme.of(context).textTheme.bodyMedium
                  ?.copyWith(color: AppPalette.ink),
            ),
          ),
        ],
      ),
    );
  }
}
