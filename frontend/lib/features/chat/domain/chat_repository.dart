import 'chat_event.dart';

/// Sends customer messages to the agent.
abstract interface class ChatRepository {
  /// Sends [message] in [sessionId] and streams the agent reply.
  ///
  /// The stream ends after a [DoneEvent] or an [ErrorEvent]. Transport
  /// failures are reported as an [ErrorEvent], not as a stream error.
  Stream<ChatEvent> send(String sessionId, String message);
}
