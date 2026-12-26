import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'api_endpoint.dart';
import 'api_failure.dart';
import 'sse_decoder.dart';
import 'sse_event.dart';

/// The transport of the API: JSON requests and SSE streams, with timeouts,
/// cancellation and errors turned into [ApiFailure]s.
///
/// Every method throws (or, for streams, emits) an [ApiFailure] only: no
/// `ClientException`, `TimeoutException` or `FormatException` leaks out.
final class ApiClient {
  /// Creates a client for [endpoint] over [httpClient] (see
  /// `createApiHttpClient`).
  ApiClient({
    required this.endpoint,
    required http.Client httpClient,
    this.requestTimeout = const Duration(seconds: 15),
    this.idleTimeout = const Duration(seconds: 45),
  }) : _http = httpClient;

  /// Where the API lives.
  final ApiEndpoint endpoint;

  /// Longest wait for the status line of a response, and for the whole body
  /// of a JSON response.
  final Duration requestTimeout;

  /// Longest silence allowed inside an open stream. The server sends a
  /// `: heartbeat` comment after 15 s without events (contract §4), so a
  /// longer silence means the connection is dead.
  final Duration idleTimeout;

  final http.Client _http;

  /// Largest error body read to find the error envelope.
  static const _maxErrorBodyBytes = 16 * 1024;

  /// Sends `GET path` and decodes its JSON body with [parse].
  ///
  /// [parse] throws a [FormatException] on a body outside the contract,
  /// reported as an [ApiProtocolFailure]. Completing [cancel] aborts the
  /// call with an [ApiCancelledFailure].
  Future<T> getJson<T>(
    String path,
    T Function(Object? json) parse, {
    Future<void>? cancel,
  }) async {
    final abort = _Abort(cancel);
    final request = http.AbortableRequest(
      'GET',
      endpoint.resolve(path),
      abortTrigger: abort.future,
    )..headers['Accept'] = 'application/json';
    try {
      final response = await _send(request, abort);
      final body = await _readBody(response, abort);
      if (response.statusCode != 200) {
        throw ApiHttpFailure.fromResponse(response.statusCode, body);
      }
      try {
        return parse(jsonDecode(body));
      } on FormatException {
        throw const ApiProtocolFailure();
      }
    } finally {
      abort.fire();
    }
  }

  /// Sends a request whose answer is an SSE stream and returns the open
  /// stream once the server answered `200 text/event-stream`.
  ///
  /// A [jsonBody] is sent as `application/json`. Throws an [ApiFailure] when
  /// the server cannot be reached, answers an error status (its error
  /// envelope becomes an [ApiHttpFailure]), answers something else than an
  /// event stream, or takes longer than [requestTimeout]. Completing [cancel]
  /// aborts the request at any time, before or after this returns.
  Future<SseConnection> openEventStream(
    String method,
    String path, {
    Object? jsonBody,
    Future<void>? cancel,
  }) async {
    final abort = _Abort(cancel);
    final request =
        http.AbortableRequest(
            method,
            endpoint.resolve(path),
            abortTrigger: abort.future,
          )
          ..headers['Accept'] = 'text/event-stream'
          ..headers['Cache-Control'] = 'no-cache';
    if (jsonBody != null) {
      request
        ..headers['Content-Type'] = 'application/json; charset=utf-8'
        ..body = jsonEncode(jsonBody);
    }
    try {
      final response = await _send(request, abort);
      if (response.statusCode != 200) {
        final body = await _readBody(response, abort);
        throw ApiHttpFailure.fromResponse(response.statusCode, body);
      }
      final contentType = response.headers['content-type'] ?? '';
      if (!contentType.toLowerCase().startsWith('text/event-stream')) {
        throw const ApiProtocolFailure();
      }
      return SseConnection._(response.stream, abort, idleTimeout);
    } on Object {
      abort.fire();
      rethrow;
    }
  }

  /// Closes the underlying HTTP client: every request still running ends.
  void close() => _http.close();

  Future<http.StreamedResponse> _send(
    http.BaseRequest request,
    _Abort abort,
  ) async {
    try {
      return await _http.send(request).timeout(requestTimeout);
    } on TimeoutException {
      throw const ApiTimeoutFailure();
    } on http.ClientException {
      throw abort.fired
          ? const ApiCancelledFailure()
          : const ApiNetworkFailure();
    }
  }

  Future<String> _readBody(http.StreamedResponse response, _Abort abort) async {
    final bytes = <int>[];
    try {
      await for (final chunk in response.stream.timeout(requestTimeout)) {
        bytes.addAll(chunk);
        if (bytes.length >= _maxErrorBodyBytes) {
          break;
        }
      }
    } on TimeoutException {
      throw const ApiTimeoutFailure();
    } on http.ClientException {
      throw abort.fired
          ? const ApiCancelledFailure()
          : const ApiNetworkFailure.connectionLost();
    }
    return utf8.decode(bytes, allowMalformed: true);
  }
}

/// An open SSE response.
///
/// [events] is single-subscription. It emits the parsed events, then ends
/// when the server closes the stream. Errors are [ApiFailure]s: an
/// [ApiTimeoutFailure] after [ApiClient.idleTimeout] without a byte (the
/// heartbeat comments count), an [ApiNetworkFailure.connectionLost] when the
/// connection drops. Cancelling the subscription, or calling [close], aborts
/// the request.
final class SseConnection {
  SseConnection._(this._body, this._abort, this._idleTimeout);

  final Stream<List<int>> _body;
  final _Abort _abort;
  final Duration _idleTimeout;
  var _listened = false;

  /// The events of the stream.
  Stream<SseEvent> get events {
    if (_listened) {
      throw StateError('SseConnection.events can only be listened to once.');
    }
    _listened = true;
    late final StreamController<SseEvent> controller;
    StreamSubscription<SseEvent>? subscription;
    Timer? idle;

    void finish() {
      idle?.cancel();
      _abort.fire();
      if (!controller.isClosed) {
        unawaited(controller.close());
      }
    }

    void fail(ApiFailure failure) {
      if (!controller.isClosed) {
        controller.addError(failure);
      }
      finish();
    }

    void restartIdleTimer() {
      idle?.cancel();
      idle = Timer(_idleTimeout, () => fail(const ApiTimeoutFailure()));
    }

    controller = StreamController<SseEvent>(
      onListen: () {
        restartIdleTimer();
        final bytes = _body.map((chunk) {
          restartIdleTimer();
          return chunk;
        });
        subscription = SseDecoder.decodeBytes(bytes).listen(
          (event) {
            if (!controller.isClosed) {
              controller.add(event);
            }
          },
          onError: (Object error) => fail(
            _abort.fired
                ? const ApiCancelledFailure()
                : error is ApiFailure
                ? error
                : const ApiNetworkFailure.connectionLost(),
          ),
          onDone: finish,
          cancelOnError: true,
        );
      },
      onCancel: () {
        idle?.cancel();
        _abort.fire();
        // Not awaited: the abort above ends the body, and waiting on a
        // half-closed socket must never block the caller's cancel().
        unawaited(subscription?.cancel() ?? Future<void>.value());
      },
    );
    return controller.stream;
  }

  /// Aborts the request. Safe to call more than once.
  void close() => _abort.fire();
}

/// One-shot abort signal of a request, fired by the caller's cancel future or
/// by the client itself (timeout, end of stream).
final class _Abort {
  _Abort(Future<void>? cancel) {
    cancel?.whenComplete(fire).ignore();
  }

  final _completer = Completer<void>();

  Future<void> get future => _completer.future;

  bool get fired => _completer.isCompleted;

  void fire() {
    if (!_completer.isCompleted) {
      _completer.complete();
    }
  }
}
