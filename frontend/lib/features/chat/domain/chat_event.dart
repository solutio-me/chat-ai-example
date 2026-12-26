import 'package:flutter/foundation.dart';

import '../../../core/domain/appointment_card.dart';
import '../../../core/domain/handoff_card.dart';

/// One event of an agent reply, as streamed by `POST /chat` (SSE), see
/// `docs/api-contract.md` §1.4 and §1.5.
///
/// A turn is `typing → (tool)* → (appointment | handoff)* → (token)* → done`,
/// or ends early with a terminal [ErrorEvent]. The set is sealed, so a `switch` over it is exhaustive.
@immutable
sealed class ChatEvent {
  const ChatEvent();
}

/// The agent is working (thinking or running tools).
final class TypingEvent extends ChatEvent {
  const TypingEvent();

  @override
  bool operator ==(Object other) => other is TypingEvent;

  @override
  int get hashCode => (TypingEvent).hashCode;

  @override
  String toString() => 'TypingEvent()';
}

/// A piece of the final answer text, to append to the agent bubble.
final class TokenEvent extends ChatEvent {
  const TokenEvent(this.text);

  final String text;

  @override
  bool operator ==(Object other) => other is TokenEvent && other.text == text;

  @override
  int get hashCode => Object.hash(TokenEvent, text);

  @override
  String toString() => 'TokenEvent(${text.length} chars)';
}

/// State of a tool call made by the agent (contract §1.5 `status`).
enum ToolStatus { running, ok, error }

/// Progress of one of the agent's tools (`get_free_slots`, `book_appointment`,
/// `cancel_appointment`, `handoff_to_human`).
final class ToolEvent extends ChatEvent {
  const ToolEvent({required this.name, required this.status});

  final String name;
  final ToolStatus status;

  @override
  bool operator ==(Object other) =>
      other is ToolEvent && other.name == name && other.status == status;

  @override
  int get hashCode => Object.hash(ToolEvent, name, status);

  @override
  String toString() => 'ToolEvent($name, ${status.name})';
}

/// A booking was confirmed: show the confirmation card in the chat.
final class AppointmentEvent extends ChatEvent {
  const AppointmentEvent(this.card);

  final AppointmentCard card;

  @override
  bool operator ==(Object other) =>
      other is AppointmentEvent && other.card == card;

  @override
  int get hashCode => Object.hash(AppointmentEvent, card);

  @override
  String toString() => 'AppointmentEvent(${card.confirmationId})';
}

/// The conversation was handed to a person.
final class HandoffEvent extends ChatEvent {
  const HandoffEvent(this.card);

  final HandoffCard card;

  @override
  bool operator ==(Object other) => other is HandoffEvent && other.card == card;

  @override
  int get hashCode => Object.hash(HandoffEvent, card);

  @override
  String toString() => 'HandoffEvent(${card.handoffId})';
}

/// The reply is complete.
final class DoneEvent extends ChatEvent {
  const DoneEvent();

  @override
  bool operator ==(Object other) => other is DoneEvent;

  @override
  int get hashCode => (DoneEvent).hashCode;

  @override
  String toString() => 'DoneEvent()';
}

/// The reply failed. [message] is safe to show to the customer.
final class ErrorEvent extends ChatEvent {
  const ErrorEvent({required this.code, required this.message});

  final String code;
  final String message;

  @override
  bool operator ==(Object other) =>
      other is ErrorEvent && other.code == code && other.message == message;

  @override
  int get hashCode => Object.hash(ErrorEvent, code, message);

  @override
  String toString() => 'ErrorEvent($code)';
}
