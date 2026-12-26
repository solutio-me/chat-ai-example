import '../../../core/contract/card_json.dart';
import '../domain/chat_event.dart';

/// Maps one SSE event of `POST /chat` (`event:` name + decoded `data:` JSON)
/// to a [ChatEvent], per `docs/api-contract.md` §1.5.
///
/// The SSE framing itself (lines, heartbeats, CRLF) is parsed by the F1
/// client before this step. Throws a [FormatException] on a payload that
/// does not match the contract.
abstract final class ChatEventJson {
  /// Builds the event named [event] from its [data] payload.
  static ChatEvent fromSse(String event, Object? data) => switch ((
    event,
    data,
  )) {
    ('typing', _) => const TypingEvent(),
    ('token', {'text': final String text}) => TokenEvent(text),
    ('tool', {'name': final String name, 'status': final String status}) =>
      ToolEvent(
        name: name,
        status:
            ToolStatus.values.asNameMap()[status] ??
            (throw FormatException('Unknown tool status: $status')),
      ),
    ('appointment', {'card': final Object? card}) => AppointmentEvent(
      CardJson.appointment(card),
    ),
    ('handoff', {'card': final Object? card}) => HandoffEvent(
      CardJson.handoff(card),
    ),
    ('done', _) => const DoneEvent(),
    ('error', {'code': final String code, 'message': final String message}) =>
      ErrorEvent(code: code, message: message),
    _ => throw FormatException('Invalid chat event "$event": $data'),
  };
}
