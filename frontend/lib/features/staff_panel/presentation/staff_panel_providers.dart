import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/domain/appointment_card.dart';
import '../../../core/domain/handoff_card.dart';
import '../domain/staff_repository.dart';
import '../staff_providers.dart';

/// The live handoff queue (newest first), from the `StaffRepository`.
final handoffQueueProvider = StreamProvider<List<HandoffCard>>(
  (ref) => ref.watch(staffRepositoryProvider).watchHandoffs(),
);

/// The live bookings (soonest first), from the `StaffRepository`.
final bookingsProvider = StreamProvider<List<AppointmentCard>>(
  (ref) => ref.watch(staffRepositoryProvider).watchAppointments(),
);

/// State of the live connection behind the panel.
final staffFeedStatusProvider = StreamProvider<StaffFeedStatus>(
  (ref) => ref.watch(staffRepositoryProvider).watchStatus(),
);
