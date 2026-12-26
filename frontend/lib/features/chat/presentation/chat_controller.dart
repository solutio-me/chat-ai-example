import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../chat_providers.dart';
import '../domain/chat_event.dart';
import 'chat_state.dart';

/// The conversation of this browser tab.
final chatControllerProvider = NotifierProvider<ChatController, ChatState>(
  ChatController.new,
);

/// Turns customer messages into [ChatRepository] calls and the streamed
/// [ChatEvent]s into [ChatState].
///
/// One reply at a time: [send] and [retry] do nothing while [ChatState.isBusy].
/// A failed reply (an [ErrorEvent], a stream error or a stream that ends
/// without [DoneEvent]) leaves an [ErrorEntry] and the chat usable.
class ChatController extends Notifier<ChatState> {
  /// Longest message the API accepts (`docs/api-contract.md` §1.2).
  static const maxMessageLength = 2000;

  StreamSubscription<ChatEvent>? _subscription;
  int _nextId = 1;

  /// Id of the agent bubble of the reply in flight, once a token arrived.
  int? _replyEntryId;

  @override
  ChatState build() {
    ref.onDispose(() => _subscription?.cancel());
    return ChatState();
  }

  /// Sends [text] as a customer message. Blank text is ignored.
  void send(String text) {
    final message = text.trim();
    if (message.isEmpty || state.isBusy) {
      return;
    }
    final ordinal = state.entries.whereType<CustomerEntry>().length + 1;
    state = state.copyWith(
      entries: [
        ...state.entries,
        CustomerEntry(id: _nextId++, ordinal: ordinal, text: message),
      ],
    );
    _request(message);
  }

  /// Sends again the message of the trailing [ErrorEntry], if any.
  void retry() {
    final last = state.entries.isEmpty ? null : state.entries.last;
    if (last is! ErrorEntry || state.isBusy) {
      return;
    }
    state = state.copyWith(
      entries: state.entries.sublist(0, state.entries.length - 1),
    );
    _request(last.message);
  }

  void _request(String message) {
    _replyEntryId = null;
    state = state.copyWith(phase: ChatPhase.waiting, activeTool: () => null);
    final Stream<ChatEvent> reply;
    try {
      reply = ref
          .read(chatRepositoryProvider)
          .send(ref.read(sessionIdProvider), message);
    } on Object {
      _fail(message);
      return;
    }
    _subscription = reply.listen(
      (event) => _onEvent(event, message),
      onError: (Object _, StackTrace _) => _fail(message),
      onDone: () {
        if (state.isBusy) {
          _fail(message);
        }
      },
      cancelOnError: true,
    );
  }

  void _onEvent(ChatEvent event, String message) {
    switch (event) {
      case TypingEvent():
        state = state.copyWith(phase: ChatPhase.waiting);
      case ToolEvent(:final name, status: ToolStatus.running):
        state = state.copyWith(activeTool: () => name);
      case ToolEvent():
        state = state.copyWith(activeTool: () => null);
      case AppointmentEvent(:final card):
        _add(AppointmentEntry(id: _nextId++, card: card));
      case HandoffEvent(:final card):
        _add(HandoffEntry(id: _nextId++, card: card));
      case TokenEvent(:final text):
        _appendToken(text);
      case DoneEvent():
        _finish();
      case ErrorEvent(:final code):
        _fail(message, code: code);
    }
  }

  void _add(ChatEntry entry) {
    state = state.copyWith(entries: [...state.entries, entry]);
  }

  void _appendToken(String chunk) {
    final id = _replyEntryId;
    if (id == null) {
      final ordinal = state.entries.whereType<AgentEntry>().length + 1;
      final entry = AgentEntry(
        id: _nextId++,
        ordinal: ordinal,
        text: chunk,
        streaming: true,
      );
      _replyEntryId = entry.id;
      state = state.copyWith(
        entries: [...state.entries, entry],
        phase: ChatPhase.streaming,
        activeTool: () => null,
      );
      return;
    }
    state = state.copyWith(
      entries: [
        for (final entry in state.entries)
          if (entry is AgentEntry && entry.id == id)
            entry.append(chunk)
          else
            entry,
      ],
    );
  }

  void _finish() {
    final id = _replyEntryId;
    _stopListening();
    state = state.copyWith(
      entries: [
        for (final entry in state.entries)
          if (entry is AgentEntry && entry.id == id)
            entry.complete()
          else
            entry,
      ],
      phase: ChatPhase.idle,
      activeTool: () => null,
    );
  }

  /// Drops the half-received reply text and shows the inline error.
  void _fail(String message, {String? code}) {
    final id = _replyEntryId;
    _stopListening();
    state = state.copyWith(
      entries: [
        for (final entry in state.entries)
          if (!(entry is AgentEntry && entry.id == id)) entry,
        ErrorEntry(id: _nextId++, message: message, code: code),
      ],
      phase: ChatPhase.idle,
      activeTool: () => null,
    );
  }

  void _stopListening() {
    _replyEntryId = null;
    unawaited(_subscription?.cancel());
    _subscription = null;
  }
}
