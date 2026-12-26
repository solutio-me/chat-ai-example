import '../../../core/domain/appointment_card.dart';
import '../../../core/domain/handoff_card.dart';

/// Live data of the staff panel.
abstract interface class StaffRepository {
  /// Emits the current handoff queue (newest first) and every change.
  Stream<List<HandoffCard>> watchHandoffs();

  /// Emits the current bookings (soonest first) and every change.
  Stream<List<AppointmentCard>> watchAppointments();
}
