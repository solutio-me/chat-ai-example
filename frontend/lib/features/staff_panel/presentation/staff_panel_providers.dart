import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/providers.dart';
import '../../../core/domain/appointment_card.dart';
import '../../../core/domain/handoff_card.dart';

/// The live handoff queue (newest first), from the `StaffRepository`.
final handoffQueueProvider = StreamProvider<List<HandoffCard>>(
  (ref) => ref.watch(staffRepositoryProvider).watchHandoffs(),
);

/// The live bookings (soonest first), from the `StaffRepository`.
final bookingsProvider = StreamProvider<List<AppointmentCard>>(
  (ref) => ref.watch(staffRepositoryProvider).watchAppointments(),
);
