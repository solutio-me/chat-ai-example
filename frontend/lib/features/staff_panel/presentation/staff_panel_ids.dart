/// Stable identifiers of the staff panel, shared by widget tests and the QA
/// in the browser.
///
/// Same rule as `AutomationIds`: each id is used as a `ValueKey` and as
/// `Semantics.identifier` (the `flt-semantics-identifier` attribute on the
/// web), for example
/// `document.querySelector('[flt-semantics-identifier="handoff-card-ho_0001"]')`.
abstract final class StaffPanelIds {
  /// The scrollable content of the panel.
  static const content = 'staff-panel-content';

  /// Shown while the live connection is down and the panel reconnects.
  static const feedReconnecting = 'staff-feed-reconnecting';

  /// The handoff queue, once it has at least one card.
  static const handoffList = 'handoff-list';

  /// Shown while the handoff queue is empty.
  static const handoffsEmpty = 'handoffs-empty';

  /// Shown when the handoff queue could not be loaded.
  static const handoffsError = 'handoffs-error';

  /// The "Retry" button of the handoff error state.
  static const handoffsRetry = 'handoffs-retry';

  /// The list of bookings, once it has at least one card.
  static const appointmentList = 'appointment-list';

  /// Shown while there is no booking.
  static const appointmentsEmpty = 'appointments-empty';

  /// Shown when the bookings could not be loaded.
  static const appointmentsError = 'appointments-error';

  /// The "Retry" button of the bookings error state.
  static const appointmentsRetry = 'appointments-retry';

  /// The card of one handoff, such as `handoff-card-ho_0001`.
  static String handoffCard(String handoffId) => 'handoff-card-$handoffId';

  /// The card of one booking, such as `appointment-card-apt_0001`.
  static String appointmentCard(String confirmationId) =>
      'appointment-card-$confirmationId';
}
