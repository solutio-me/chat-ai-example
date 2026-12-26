import 'package:flutter/material.dart';

import '../../../../core/domain/appointment_card.dart';
import '../../../../core/domain/handoff_card.dart';
import '../../../../core/format/demo_format.dart';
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

  /// Name shown when the customer did not give one.
  static const unnamedCustomer = 'Unnamed customer';

  /// Who the queue belongs to.
  static const assignee = 'Sam';

  String get _customer => handoff.customerName ?? unnamedCustomer;

  String get _received => DemoFormat.time(businessTime.wall(handoff.createdAt));

  String get _bookingLine {
    final booking = this.booking;
    if (booking == null) {
      return 'No booking on file';
    }
    final when = DemoFormat.dayAndTime(businessTime.wall(booking.startAt));
    return 'Booked: ${booking.service}, $when';
  }

  String get _semanticLabel => [
    if (fresh) 'New handoff.',
    'Handoff ${handoff.handoffId} for $assignee.',
    'Reason: ${reasonLabel(handoff.reason)}.',
    'Customer: $_customer.',
    'Received at $_received.',
    'Status: queued.',
    'Agent summary: ${handoff.summary}',
    'Context: $_bookingLine.',
  ].join(' ');

  @override
  Widget build(BuildContext context) {
    final id = StaffPanelIds.handoffCard(handoff.handoffId);
    final textTheme = Theme.of(context).textTheme;
    final (reasonBackground, reasonText) = StaffColors.reason(handoff.reason);

    return Semantics(
      identifier: id,
      container: true,
      label: _semanticLabel,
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
                          text: reasonLabel(handoff.reason),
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
                      _received,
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
                _customer,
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
                      'Queued for $assignee',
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
              const Caption('Agent summary'),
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
                      const Caption('Context'),
                      const SizedBox(height: AppSpacing.xs),
                      _ContextLine(
                        icon: Icons.event_outlined,
                        text: _bookingLine,
                      ),
                      _ContextLine(
                        icon: Icons.tag,
                        text: 'Handoff ${handoff.handoffId}',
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
