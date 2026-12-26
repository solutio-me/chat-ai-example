import 'dart:async';
import 'dart:convert';

import '../../../core/network/api_client.dart';
import '../../../core/network/api_failure.dart';
import '../../../core/network/sse_event.dart';
import '../domain/chat_event.dart';
import '../domain/chat_repository.dart';
import 'chat_event_json.dart';

/// [ChatRepository] over `POST /chat` (SSE), `docs/api-contract.md` §1.
///
/// Each [send] returns a single-subscription stream that ends with exactly
/// one [DoneEvent] or [ErrorEvent]: every transport failure (no connection,
/// error status, timeout, dropped stream, payload outside the contract)
/// becomes an [ErrorEvent] whose message is safe to show, with a code from
/// [ApiErrorCode].
///
/// Cancelling the subscription aborts the request. A new [send] in the same
/// session aborts the reply still streaming there, which then ends with an
/// [ErrorEvent] coded [ApiErrorCode.cancelled]; so does every reply still
/// streaming when the repository is [dispose]d (page closed).
final class HttpChatRepository implements ChatRepository {
  /// Creates a repository talking to the API through [api].
  HttpChatRepository(this._api);

  final ApiClient _api;
  final _replies = <String, _Reply>{};
  var _disposed = false;

  @override
  Stream<ChatEvent> send(String sessionId, String message) {
    final reply = _Reply(_api, sessionId, message, onClosed: _forget);
    return reply.start(
      onListen: () {
        if (_disposed) {
          reply.cancel();
          return;
        }
        _replies.remove(sessionId)?.cancel();
        _replies[sessionId] = reply;
      },
    );
  }

  /// Aborts every reply still streaming. The repository must not be used
  /// afterwards.
  void dispose() {
    _disposed = true;
    for (final reply in _replies.values.toList()) {
      reply.cancel();
    }
    _replies.clear();
  }

  void _forget(_Reply reply) {
    if (identical(_replies[reply.sessionId], reply)) {
      _replies.remove(reply.sessionId);
    }
  }
}

/// One agent reply: the request, its stream and its end.
final class _Reply {
  _Reply(this._api, this.sessionId, this._message, {required this.onClosed});

  final ApiClient _api;
  final String sessionId;
  final String _message;
  final void Function(_Reply) onClosed;

  final _cancel = Completer<void>();
  late final StreamController<ChatEvent> _out;
  SseConnection? _connection;

  Stream<ChatEvent> start({required void Function() onListen}) {
    _out = StreamController<ChatEvent>(
      onListen: () {
        onListen();
        if (!_out.isClosed) {
          unawaited(_run());
        }
      },
      onCancel: () {
        _abort();
        onClosed(this);
      },
    );
    return _out.stream;
  }

  /// Ends the reply with a `cancelled` error (superseded or disposed).
  void cancel() {
    _finish(
      const ErrorEvent(
        code: ApiErrorCode.cancelled,
        message: 'This reply was cancelled.',
      ),
    );
  }

  Future<void> _run() async {
    try {
      final connection = await _api.openEventStream(
        'POST',
        '/chat',
        jsonBody: {'session_id': sessionId, 'message': _message},
        cancel: _cancel.future,
      );
      if (_out.isClosed) {
        connection.close();
        return;
      }
      _connection = connection;
      await for (final sse in connection.events) {
        final event = _decode(sse);
        if (event == null) {
          continue;
        }
        if (event is DoneEvent || event is ErrorEvent) {
          _finish(event);
          return;
        }
        if (!_out.isClosed) {
          _out.add(event);
        }
      }
      _finish(_errorFrom(const ApiNetworkFailure.connectionLost()));
    } on ApiFailure catch (failure) {
      _finish(_errorFrom(failure));
    }
  }

  /// The chat event of [sse], or `null` for an event name the contract does
  /// not define (ignored, so a newer server does not break this client).
  ChatEvent? _decode(SseEvent sse) {
    if (!_contractEvents.contains(sse.event)) {
      return null;
    }
    try {
      return ChatEventJson.fromSse(sse.event, jsonDecode(sse.data));
    } on FormatException {
      throw const ApiProtocolFailure();
    }
  }

  ErrorEvent _errorFrom(ApiFailure failure) =>
      ErrorEvent(code: failure.code, message: failure.message);

  void _finish(ChatEvent terminal) {
    _abort();
    if (_out.isClosed) {
      return;
    }
    _out.add(terminal);
    unawaited(_out.close());
    onClosed(this);
  }

  void _abort() {
    if (!_cancel.isCompleted) {
      _cancel.complete();
    }
    _connection?.close();
  }

  static const _contractEvents = {
    'typing',
    'tool',
    'token',
    'appointment',
    'handoff',
    'done',
    'error',
  };
}
