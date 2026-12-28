import '../../core/domain/appointment_card.dart';
import '../../core/domain/handoff_card.dart';
import '../../features/chat/domain/chat_event.dart';
import '../../features/chat/domain/chat_repository.dart';
import '../../features/staff_panel/domain/staff_repository.dart';
import 'scripted_backend.dart';

/// [ChatRepository] backed by the in-memory [ScriptedBackend].
final class ScriptedChatRepository implements ChatRepository {
  /// Creates a repository over [backend].
  const ScriptedChatRepository(this._backend);

  final ScriptedBackend _backend;

  @override
  Stream<ChatEvent> send(String sessionId, String message) =>
      _backend.reply(sessionId, message);
}

/// [StaffRepository] backed by the in-memory [ScriptedBackend].
final class ScriptedStaffRepository implements StaffRepository {
  /// Creates a repository over [backend].
  const ScriptedStaffRepository(this._backend);

  final ScriptedBackend _backend;

  @override
  Stream<List<HandoffCard>> watchHandoffs() => _backend.watchHandoffs();

  @override
  Stream<List<AppointmentCard>> watchAppointments() =>
      _backend.watchAppointments();

  /// The in-memory backend never drops: always live.
  @override
  Stream<StaffFeedStatus> watchStatus() => Stream.value(StaffFeedStatus.live);
}
