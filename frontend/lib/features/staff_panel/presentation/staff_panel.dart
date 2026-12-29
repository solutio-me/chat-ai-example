import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/core_providers.dart';
import '../../../core/domain/appointment_card.dart';
import '../../../core/domain/handoff_card.dart';
import '../../../core/l10n/app_strings.dart';
import '../../../core/theme/app_palette.dart';
import '../../../core/theme/app_spacing.dart';
import '../domain/staff_repository.dart';
import 'fresh_items.dart';
import 'staff_panel_ids.dart';
import 'staff_panel_providers.dart';
import 'widgets/appear.dart';
import 'widgets/appointment_card_view.dart';
import 'widgets/handoff_card_view.dart';

/// Sam's staff panel: the handoff queue with the agent's summaries, and the
/// bookings the agent made. Both update live from the `StaffRepository`.
class StaffPanel extends StatelessWidget {
  /// Creates the panel.
  const StaffPanel({this.highlightFor = defaultHighlight, super.key});

  /// How long a card that just arrived stays highlighted.
  final Duration highlightFor;

  /// Long enough to cut to the panel after the reply finished streaming.
  static const defaultHighlight = Duration(seconds: 20);

  /// Widest the content gets, so lines stay readable on a large window.
  static const maxContentWidth = 640.0;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      identifier: StaffPanelIds.content,
      container: true,
      explicitChildNodes: true,
      child: Align(
        alignment: Alignment.topCenter,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: maxContentWidth),
          child: CustomScrollView(
            key: const ValueKey(StaffPanelIds.content),
            slivers: [
              const SliverPadding(
                padding: EdgeInsets.fromLTRB(
                  AppSpacing.lg,
                  AppSpacing.lg,
                  AppSpacing.lg,
                  0,
                ),
                sliver: SliverToBoxAdapter(child: _PanelHeader()),
              ),
              const SliverPadding(
                padding: EdgeInsets.symmetric(horizontal: AppSpacing.lg),
                sliver: SliverToBoxAdapter(child: _FeedNotice()),
              ),
              SliverPadding(
                padding: const EdgeInsets.all(AppSpacing.lg),
                sliver: SliverList.list(
                  children: [
                    _HandoffSection(highlightFor: highlightFor),
                    const SizedBox(height: AppSpacing.xl),
                    _BookingSection(highlightFor: highlightFor),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _PanelHeader extends StatelessWidget {
  const _PanelHeader();

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final strings = AppStrings.of(context);
    return Semantics(
      header: true,
      child: Row(
        children: [
          const ExcludeSemantics(
            child: CircleAvatar(
              radius: 20,
              backgroundColor: AppPalette.slate,
              child: Text(
                'S',
                style: TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w700,
                  fontSize: 18,
                ),
              ),
            ),
          ),
          const SizedBox(width: AppSpacing.md),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  strings.staffPanelTitle,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: textTheme.titleLarge?.copyWith(fontSize: 22),
                ),
                Text(
                  strings.signedInAs,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: textTheme.bodyMedium?.copyWith(
                    color: AppPalette.inkMuted,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Says, inline, that live updates are paused while the panel reconnects;
/// the last lists stay on screen meanwhile. Takes no space otherwise.
class _FeedNotice extends ConsumerWidget {
  const _FeedNotice();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final status = ref.watch(staffFeedStatusProvider).value;
    if (status != StaffFeedStatus.reconnecting) {
      return const SizedBox.shrink();
    }
    final textTheme = Theme.of(context).textTheme;
    return Semantics(
      key: const ValueKey(StaffPanelIds.feedReconnecting),
      identifier: StaffPanelIds.feedReconnecting,
      container: true,
      liveRegion: true,
      child: Padding(
        padding: const EdgeInsets.only(top: AppSpacing.md),
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: AppPalette.badgeBackground,
            borderRadius: BorderRadius.circular(AppSpacing.radius),
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.md,
              vertical: AppSpacing.sm,
            ),
            child: Row(
              children: [
                const ExcludeSemantics(
                  child: Icon(
                    Icons.sync_problem_outlined,
                    size: 18,
                    color: AppPalette.badgeText,
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: Text(
                    AppStrings.of(context).liveUpdatesPaused,
                    style: textTheme.bodyMedium?.copyWith(
                      color: AppPalette.badgeText,
                    ),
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

/// Tracks which items of [provider] just arrived and rebuilds when a
/// highlight ends.
mixin _FreshTracking<W extends ConsumerStatefulWidget, T> on ConsumerState<W> {
  late final FreshItems fresh;

  Duration get highlightFor;
  StreamProvider<List<T>> get provider;
  String idOf(T item);

  @override
  void initState() {
    super.initState();
    fresh = FreshItems(
      duration: highlightFor,
      onExpired: () {
        if (mounted) {
          setState(() {});
        }
      },
    );
    ref.listenManual<AsyncValue<List<T>>>(provider, (_, next) {
      final items = next.value;
      if (next.hasValue && items != null) {
        fresh.update(items.map(idOf));
      }
    }, fireImmediately: true);
  }

  @override
  void dispose() {
    fresh.dispose();
    super.dispose();
  }
}

class _HandoffSection extends ConsumerStatefulWidget {
  const _HandoffSection({required this.highlightFor});

  final Duration highlightFor;

  @override
  ConsumerState<_HandoffSection> createState() => _HandoffSectionState();
}

class _HandoffSectionState extends ConsumerState<_HandoffSection>
    with _FreshTracking<_HandoffSection, HandoffCard> {
  @override
  Duration get highlightFor => widget.highlightFor;

  @override
  StreamProvider<List<HandoffCard>> get provider => handoffQueueProvider;

  @override
  String idOf(HandoffCard item) => item.handoffId;

  @override
  Widget build(BuildContext context) {
    final handoffs = ref.watch(handoffQueueProvider);
    final bookings = ref.watch(bookingsProvider).value ?? const [];
    final businessTime = ref.watch(businessTimeProvider);
    final strings = AppStrings.of(context);

    return _Section(
      title: strings.handoffsTitle,
      subtitle: strings.handoffsSubtitle,
      count: handoffs.value?.length,
      body: switch (handoffs) {
        AsyncValue(:final List<HandoffCard> value) when value.isEmpty =>
          _EmptyState(
            id: StaffPanelIds.handoffsEmpty,
            icon: Icons.inbox_outlined,
            title: strings.noHandoffsTitle,
            message: strings.noHandoffsMessage,
          ),
        AsyncValue(:final List<HandoffCard> value) => _CardList(
          id: StaffPanelIds.handoffList,
          label: strings.handoffQueueLabel(value.length),
          children: [
            for (final handoff in value)
              Appear(
                key: ValueKey('appear-${handoff.handoffId}'),
                animate: fresh.isFresh(handoff.handoffId),
                child: HandoffCardView(
                  handoff: handoff,
                  businessTime: businessTime,
                  booking: _bookingOf(handoff, bookings),
                  fresh: fresh.isFresh(handoff.handoffId),
                ),
              ),
          ],
        ),
        AsyncValue(hasError: true) when !handoffs.isLoading => _ErrorState(
          id: StaffPanelIds.handoffsError,
          retryId: StaffPanelIds.handoffsRetry,
          message: strings.couldNotLoadHandoffs,
          onRetry: () => ref.invalidate(handoffQueueProvider),
        ),
        _ => const _Loading(),
      },
    );
  }

  /// The customer's soonest standing booking, as context for the staff.
  ///
  /// The frozen contract has no `context` field on `HandoffCard`
  /// (`docs/api-contract.md` §3.2), so the panel derives it from the
  /// bookings it already shows, matching on the customer name. This is a
  /// display hint only, never an identity check (the backend keys
  /// ownership on the session).
  static AppointmentCard? _bookingOf(
    HandoffCard handoff,
    List<AppointmentCard> bookings,
  ) {
    final name = handoff.customerName;
    if (name == null) {
      return null;
    }
    for (final booking in bookings) {
      if (booking.customerName == name &&
          booking.status == AppointmentStatus.booked) {
        return booking;
      }
    }
    return null;
  }
}

class _BookingSection extends ConsumerStatefulWidget {
  const _BookingSection({required this.highlightFor});

  final Duration highlightFor;

  @override
  ConsumerState<_BookingSection> createState() => _BookingSectionState();
}

class _BookingSectionState extends ConsumerState<_BookingSection>
    with _FreshTracking<_BookingSection, AppointmentCard> {
  @override
  Duration get highlightFor => widget.highlightFor;

  @override
  StreamProvider<List<AppointmentCard>> get provider => bookingsProvider;

  @override
  String idOf(AppointmentCard item) => item.confirmationId;

  @override
  Widget build(BuildContext context) {
    final bookings = ref.watch(bookingsProvider);
    final businessTime = ref.watch(businessTimeProvider);
    final strings = AppStrings.of(context);

    return _Section(
      title: strings.bookingsTitle,
      subtitle: strings.bookingsSubtitle,
      count: bookings.value?.length,
      body: switch (bookings) {
        AsyncValue(:final List<AppointmentCard> value) when value.isEmpty =>
          _EmptyState(
            id: StaffPanelIds.appointmentsEmpty,
            icon: Icons.event_available_outlined,
            title: strings.noBookingsTitle,
            message: strings.noBookingsMessage,
          ),
        AsyncValue(:final List<AppointmentCard> value) => _CardList(
          id: StaffPanelIds.appointmentList,
          label: strings.bookingsLabel(value.length),
          children: [
            for (final booking in value)
              Appear(
                key: ValueKey('appear-${booking.confirmationId}'),
                animate: fresh.isFresh(booking.confirmationId),
                child: AppointmentCardView(
                  appointment: booking,
                  businessTime: businessTime,
                  fresh: fresh.isFresh(booking.confirmationId),
                ),
              ),
          ],
        ),
        AsyncValue(hasError: true) when !bookings.isLoading => _ErrorState(
          id: StaffPanelIds.appointmentsError,
          retryId: StaffPanelIds.appointmentsRetry,
          message: strings.couldNotLoadBookings,
          onRetry: () => ref.invalidate(bookingsProvider),
        ),
        _ => const _Loading(),
      },
    );
  }
}

class _Section extends StatelessWidget {
  const _Section({
    required this.title,
    required this.subtitle,
    required this.count,
    required this.body,
  });

  final String title;
  final String subtitle;
  final int? count;
  final Widget body;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final count = this.count;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          header: true,
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              Flexible(
                child: Text(
                  title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: textTheme.titleLarge,
                ),
              ),
              if (count != null) ...[
                const SizedBox(width: AppSpacing.sm),
                _CountBadge(count: count),
              ],
            ],
          ),
        ),
        Text(
          subtitle,
          style: textTheme.bodyMedium?.copyWith(color: AppPalette.inkMuted),
        ),
        const SizedBox(height: AppSpacing.md),
        body,
      ],
    );
  }
}

class _CountBadge extends StatelessWidget {
  const _CountBadge({required this.count});

  final int count;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: count == 0 ? AppPalette.line : AppPalette.slate,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.sm + 2,
          vertical: 2,
        ),
        child: Text(
          '$count',
          style: Theme.of(context).textTheme.labelLarge?.copyWith(
            color: count == 0 ? AppPalette.ink : Colors.white,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }
}

class _CardList extends StatelessWidget {
  const _CardList({
    required this.id,
    required this.label,
    required this.children,
  });

  final String id;
  final String label;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      identifier: id,
      label: label,
      container: true,
      explicitChildNodes: true,
      child: Column(
        key: ValueKey(id),
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (index, child) in children.indexed) ...[
            if (index > 0) const SizedBox(height: AppSpacing.md),
            child,
          ],
        ],
      ),
    );
  }
}

class _EmptyState extends StatelessWidget {
  const _EmptyState({
    required this.id,
    required this.icon,
    required this.title,
    required this.message,
  });

  final String id;
  final IconData icon;
  final String title;
  final String message;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Semantics(
      identifier: id,
      container: true,
      label: '$title. $message',
      child: ExcludeSemantics(
        child: Container(
          key: ValueKey(id),
          padding: const EdgeInsets.all(AppSpacing.lg),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(AppSpacing.radius),
            border: Border.all(color: AppPalette.line, width: 2),
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, size: 28, color: AppPalette.inkMuted),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: textTheme.titleMedium),
                    const SizedBox(height: AppSpacing.xs),
                    Text(
                      message,
                      style: textTheme.bodyMedium?.copyWith(
                        color: AppPalette.inkMuted,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ErrorState extends StatelessWidget {
  const _ErrorState({
    required this.id,
    required this.retryId,
    required this.message,
    required this.onRetry,
  });

  final String id;
  final String retryId;

  /// A plain message: the error itself is never shown (it may carry
  /// technical details).
  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Semantics(
      identifier: id,
      container: true,
      explicitChildNodes: true,
      child: Container(
        key: ValueKey(id),
        padding: const EdgeInsets.all(AppSpacing.lg),
        decoration: BoxDecoration(
          color: const Color(0xFFFDECEA),
          borderRadius: BorderRadius.circular(AppSpacing.radius),
        ),
        child: Row(
          children: [
            const Icon(Icons.error_outline, color: AppPalette.error),
            const SizedBox(width: AppSpacing.md),
            Expanded(
              child: Text(
                message,
                style: textTheme.bodyLarge?.copyWith(color: AppPalette.ink),
              ),
            ),
            const SizedBox(width: AppSpacing.sm),
            Semantics(
              identifier: retryId,
              button: true,
              child: TextButton(
                key: ValueKey(retryId),
                onPressed: onRetry,
                child: Text(AppStrings.of(context).retry),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Loading extends StatelessWidget {
  const _Loading();

  @override
  Widget build(BuildContext context) {
    return const Padding(
      padding: EdgeInsets.all(AppSpacing.lg),
      child: Center(
        child: SizedBox.square(
          dimension: 24,
          child: CircularProgressIndicator(strokeWidth: 2.5),
        ),
      ),
    );
  }
}
