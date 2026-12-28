import '../../../core/domain/appointment_card.dart';
import '../../../core/domain/handoff_card.dart';

/// State of the live connection of the staff panel.
enum StaffFeedStatus {
  /// First connection in progress: nothing loaded yet.
  connecting,

  /// Lists loaded and live: changes show up as they happen.
  live,

  /// The connection dropped; the last lists stay on screen while the
  /// repository reconnects and reloads them.
  reconnecting,
}

/// Live data of the staff panel.
abstract interface class StaffRepository {
  /// Emits the current handoff queue (newest first) and every change.
  Stream<List<HandoffCard>> watchHandoffs();

  /// Emits the current bookings (soonest first) and every change.
  Stream<List<AppointmentCard>> watchAppointments();

  /// Emits the current state of the live connection and every change.
  Stream<StaffFeedStatus> watchStatus();
}
