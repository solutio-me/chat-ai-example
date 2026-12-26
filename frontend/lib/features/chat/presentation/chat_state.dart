import 'package:flutter/foundation.dart';

import '../../../core/domain/appointment_card.dart';
import '../../../core/domain/handoff_card.dart';

/// One line of the conversation, in display order.
@immutable
sealed class ChatEntry {
  const ChatEntry(this.id);

  /// Unique within a conversation; used as the list item key.
  final int id;
}

/// A message typed by the customer.
final class CustomerEntry extends ChatEntry {
  const CustomerEntry({
    required int id,
    required this.ordinal,
    required this.text,
  }) : super(id);

  /// Position among the customer messages, counted from 1.
  final int ordinal;

  final String text;
}

/// A reply of the agent, possibly still receiving tokens.
final class AgentEntry extends ChatEntry {
  const AgentEntry({
    required int id,
    required this.ordinal,
    required this.text,
    this.streaming = false,
  }) : super(id);

  /// Position among the agent replies, counted from 1.
  final int ordinal;

  /// The text received so far.
  final String text;

  /// Whether more tokens may still arrive.
  final bool streaming;

  /// A copy with [chunk] appended.
  AgentEntry append(String chunk) => AgentEntry(
    id: id,
    ordinal: ordinal,
    text: text + chunk,
    streaming: streaming,
  );

  /// A copy marked as complete.
  AgentEntry complete() => AgentEntry(id: id, ordinal: ordinal, text: text);
}

/// A booking confirmed during the conversation.
final class AppointmentEntry extends ChatEntry {
  const AppointmentEntry({required int id, required this.card}) : super(id);

  final AppointmentCard card;
}

/// The conversation was passed to a person.
final class HandoffEntry extends ChatEntry {
  const HandoffEntry({required int id, required this.card}) : super(id);

  final HandoffCard card;
}

/// A reply failed; [message] is the customer message to send again.
final class ErrorEntry extends ChatEntry {
  const ErrorEntry({required int id, required this.message, this.code})
    : super(id);

  final String message;

  /// The error code of the failed reply (`message_too_long`...), when the
  /// server or the client said one; `null` for a stream that just stopped.
  final String? code;
}

/// What the agent is doing right now.
enum ChatPhase {
  /// Nothing in flight: the customer can type.
  idle,

  /// A message was sent; no reply text has arrived yet.
  waiting,

  /// Reply text is arriving.
  streaming,
}

/// Everything the chat screen shows.
@immutable
final class ChatState {
  ChatState({
    List<ChatEntry> entries = const [],
    this.phase = ChatPhase.idle,
    this.activeTool,
  }) : entries = List.unmodifiable(entries);

  /// The conversation, oldest first. Read-only: build a new list and pass it
  /// to [copyWith].
  final List<ChatEntry> entries;

  final ChatPhase phase;

  /// Name of the tool the agent is running (`get_free_slots`...), if any.
  final String? activeTool;

  /// Whether a reply is in flight (input disabled).
  bool get isBusy => phase != ChatPhase.idle;

  /// Whether the "typing..." indicator shows: before the first token.
  bool get showsTyping => phase == ChatPhase.waiting;

  ChatState copyWith({
    List<ChatEntry>? entries,
    ChatPhase? phase,
    String? Function()? activeTool,
  }) => ChatState(
    entries: entries ?? this.entries,
    phase: phase ?? this.phase,
    activeTool: activeTool == null ? this.activeTool : activeTool(),
  );
}
