import 'dart:async';
import 'dart:convert';
import 'dart:io';

/// A local HTTP server that plays the API of `docs/api-contract.md` from the
/// golden fixtures of `contracts/fixtures/`.
///
/// Used by the repository tests (in process, on a free port) and by
/// `tool/scripted_api_server.dart` (QA in the browser). It only uses
/// `dart:io`, so it also runs under plain `dart run`.
///
/// SSE responses are written on the raw socket: each write is flushed at
/// once (no server-side buffering), the body ends when the socket closes,
/// and a test can cut the connection abruptly with [SseWriter.drop].
final class FakeApiServer {
  FakeApiServer._(this._server, this.fixturesDir, this.cors);

  /// Starts the server on [port] (0 = a free port) of the loopback address.
  ///
  /// [fixturesDir] is `contracts/fixtures`. With [cors], every response
  /// allows any origin (for `flutter run` on another port).
  static Future<FakeApiServer> start({
    required Directory fixturesDir,
    int port = 0,
    bool cors = false,
  }) async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, port);
    final fake = FakeApiServer._(server, fixturesDir, cors);
    server.listen((request) => unawaited(fake._handle(request)));
    return fake;
  }

  final HttpServer _server;

  /// Root of the golden fixtures.
  final Directory fixturesDir;

  /// Whether responses carry permissive CORS headers.
  final bool cors;

  /// Base URL of the server.
  Uri get baseUrl => Uri.parse('http://127.0.0.1:${_server.port}');

  /// Every request received, in order.
  final requests = <FakeRequest>[];

  /// Route handlers by `METHOD /path`. Tests replace them freely; the
  /// defaults play the contract.
  late final handlers = <String, FakeHandler>{
    'POST /chat': _chatFromFixtures,
    'GET /appointments': (r) => r.json(200, {'appointments': appointments}),
    'GET /handoffs': (r) => r.json(200, {'handoffs': handoffs}),
    'GET /events': openEvents,
    'GET /health': (r) => r.json(200, _fixtureJson('panel/health.json')),
  };

  /// State of the panel (JSON cards), served by `/appointments` and
  /// `/handoffs` and updated by the cards streamed in the chat.
  final appointments = <Object?>[];

  /// See [appointments]. Newest first.
  final handoffs = <Object?>[];

  /// Pause between two SSE events of a chat reply.
  Duration chatEventDelay = Duration.zero;

  /// Size of each write of a chat reply, in bytes (0 = one write per event).
  int chatChunkBytes = 0;

  /// Interval of the `: heartbeat` comments on `/events` (0 = none).
  Duration heartbeatInterval = Duration.zero;

  /// The `/events` streams currently open.
  List<SseWriter> get eventStreams => List.unmodifiable(_eventStreams);
  final _eventStreams = <SseWriter>[];

  /// How many `/events` streams were opened since the start.
  int get eventsConnections => _eventsConnections;
  var _eventsConnections = 0;

  final _eventsConnected = StreamController<SseWriter>.broadcast();

  /// Completes when the [count]-th `/events` stream since the start opens.
  Future<SseWriter> eventsConnection(int count) {
    if (_eventsConnections >= count && _eventStreams.isNotEmpty) {
      return Future.value(_eventStreams.last);
    }
    return _eventsConnected.stream.firstWhere(
      (_) => _eventsConnections >= count,
    );
  }

  /// Opens an `/events` stream for [request] and keeps it in
  /// [eventStreams] until it closes.
  Future<void> openEvents(FakeRequest request) async {
    final writer = await request.openSse();
    _eventStreams.add(writer);
    _eventsConnections++;
    _eventsConnected.add(writer);
    Timer? heartbeat;
    if (heartbeatInterval > Duration.zero) {
      heartbeat = Timer.periodic(
        heartbeatInterval,
        (_) => unawaited(writer.write(': heartbeat\n\n')),
      );
    }
    await writer.closed;
    heartbeat?.cancel();
    _eventStreams.remove(writer);
  }

  /// Sends one `event:`/`data:` frame to every open `/events` stream.
  Future<void> publish(String event, Object? data) async {
    final frame = 'event: $event\ndata: ${jsonEncode(data)}\n\n';
    await Future.wait([for (final s in eventStreams) s.write(frame)]);
  }

  /// Cuts every open `/events` connection abruptly (no clean end).
  void dropEvents() {
    for (final stream in eventStreams) {
      stream.drop();
    }
  }

  /// Stops the server and cuts every open connection.
  Future<void> close() async {
    dropEvents();
    await _eventsConnected.close();
    await _server.close(force: true);
  }

  Future<void> _handle(HttpRequest http) async {
    final body = await utf8.decoder.bind(http).join();
    final request = FakeRequest._(http, body, cors);
    requests.add(request);
    if (cors && http.method == 'OPTIONS') {
      await request.empty(204);
      return;
    }
    final handler = handlers['${http.method} ${http.uri.path}'];
    try {
      if (handler == null) {
        await request.json(404, _error('not_found', 'Not found.'));
      } else {
        await handler(request);
      }
    } on Object catch (error) {
      // A handler that failed after the headers went out cannot answer.
      stderr.writeln('FakeApiServer: ${http.method} ${http.uri}: $error');
    }
  }

  Future<void> _chatFromFixtures(FakeRequest request) async {
    final Object? json;
    try {
      json = jsonDecode(request.body);
    } on FormatException {
      await request.json(422, _fixtureJson('errors/invalid_request.json'));
      return;
    }
    if (json case {'session_id': String _, 'message': final String message}
        when message.trim().isNotEmpty) {
      if (message.trim().length > 2000) {
        await request.json(413, _fixtureJson('errors/message_too_long.json'));
        return;
      }
      final name = _chatFixtureFor(message.trim());
      if (name == null) {
        await request.json(
          422,
          _error('invalid_request', 'This demo server only knows the demo.'),
        );
        return;
      }
      await streamChatFixture(request, 'chat/$name.sse');
      return;
    }
    await request.json(422, _fixtureJson('errors/invalid_request.json'));
  }

  /// Streams the `.sse` fixture at [path] as a chat reply, one event every
  /// [chatEventDelay], in writes of [chatChunkBytes]. The cards it carries
  /// update the panel state and go out on `/events`, as the real API does.
  Future<void> streamChatFixture(FakeRequest request, String path) async {
    final text = File('${fixturesDir.path}/$path').readAsStringSync();
    final writer = await request.openSse();
    for (final frame in _frames(text)) {
      if (writer.isClosed) {
        return;
      }
      if (chatEventDelay > Duration.zero) {
        await Future<void>.delayed(chatEventDelay);
      }
      await writer.write(frame, chunkBytes: chatChunkBytes);
      await _applyCard(frame);
    }
    await writer.end();
  }

  Future<void> _applyCard(String frame) async {
    final event = RegExp(
      r'^event: (\w+)$',
      multiLine: true,
    ).firstMatch(frame)?.group(1);
    final data = RegExp(
      r'^data: (.*)$',
      multiLine: true,
    ).firstMatch(frame)?.group(1);
    if (data == null || (event != 'appointment' && event != 'handoff')) {
      return;
    }
    final card = (jsonDecode(data) as Map<String, Object?>)['card'];
    if (event == 'appointment') {
      appointments.add(card);
    } else {
      handoffs.insert(0, card);
    }
    await publish(event!, {'card': card});
  }

  String? _chatFixtureFor(String message) {
    final dir = Directory('${fixturesDir.path}/chat');
    for (final file in dir.listSync().whereType<File>()) {
      final name = file.uri.pathSegments.last;
      if (!name.endsWith('.request.json')) {
        continue;
      }
      final json = jsonDecode(file.readAsStringSync());
      if (json case {'message': final String expected}
          when expected.trim() == message) {
        return name.replaceFirst('.request.json', '');
      }
    }
    return null;
  }

  Object? _fixtureJson(String path) =>
      jsonDecode(File('${fixturesDir.path}/$path').readAsStringSync());

  static Map<String, Object?> _error(String code, String message) => {
    'error': {'code': code, 'message': message},
  };

  /// Splits an SSE text into its frames, each keeping its blank line.
  static List<String> _frames(String text) => [
    for (final match in RegExp(r'[\s\S]*?(\r?\n\r?\n)').allMatches(text))
      match.group(0)!,
  ];
}

/// Handles one request of a [FakeApiServer].
typedef FakeHandler = FutureOr<void> Function(FakeRequest request);

/// A request received by a [FakeApiServer], with helpers to answer it.
final class FakeRequest {
  FakeRequest._(this._http, this.body, this._cors);

  final HttpRequest _http;
  final bool _cors;

  /// The whole request body, decoded as UTF-8.
  final String body;

  /// The request method.
  String get method => _http.method;

  /// The request path.
  String get path => _http.uri.path;

  /// The request headers.
  HttpHeaders get headers => _http.headers;

  /// Answers [status] with [json] as the body.
  Future<void> json(int status, Object? json) => text(
    status,
    jsonEncode(json),
    contentType: 'application/json; charset=utf-8',
  );

  /// Answers [status] with [body] as the body.
  Future<void> text(
    int status,
    String body, {
    String contentType = 'text/plain; charset=utf-8',
  }) async {
    final response = _http.response..statusCode = status;
    response.headers.set('Content-Type', contentType);
    _addCors(response.headers);
    response.write(body);
    await response.close();
  }

  /// Answers [status] with no body.
  Future<void> empty(int status) async {
    final response = _http.response..statusCode = status;
    _addCors(response.headers);
    await response.close();
  }

  /// Takes over the connection and writes the status line and headers of a
  /// streamed response. The body is then written with the returned writer.
  Future<SseWriter> openSse({
    int status = 200,
    String contentType = 'text/event-stream; charset=utf-8',
  }) async {
    // The SseWriter owns the socket and closes it.
    // ignore: close_sinks
    final socket = await _http.response.detachSocket(writeHeaders: false);
    socket.setOption(SocketOption.tcpNoDelay, true);
    final writer = SseWriter._(socket);
    final head = StringBuffer()
      ..write('HTTP/1.1 $status ${_reason(status)}\r\n')
      ..write('Content-Type: $contentType\r\n')
      ..write('Cache-Control: no-cache\r\n')
      ..write('X-Accel-Buffering: no\r\n')
      ..write('Connection: close\r\n');
    if (_cors) {
      head
        ..write('Access-Control-Allow-Origin: *\r\n')
        ..write('Access-Control-Allow-Headers: *\r\n')
        ..write('Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n');
    }
    head.write('\r\n');
    await writer.write(head.toString());
    return writer;
  }

  /// Never answers: the client waits until its own timeout.
  Future<void> hang(Duration duration) => Future<void>.delayed(duration);

  void _addCors(HttpHeaders headers) {
    if (_cors) {
      headers
        ..set('Access-Control-Allow-Origin', '*')
        ..set('Access-Control-Allow-Headers', '*')
        ..set('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
    }
  }

  static String _reason(int status) => switch (status) {
    200 => 'OK',
    404 => 'Not Found',
    500 => 'Internal Server Error',
    503 => 'Service Unavailable',
    _ => 'Status',
  };
}

/// Writes the body of a streamed response on the raw socket.
final class SseWriter {
  SseWriter._(this._socket) {
    _socket.listen(
      (_) {},
      onDone: _markClosed,
      onError: (Object _) => _markClosed(),
      cancelOnError: true,
    );
    _socket.done
        .then(
          (_) => _markClosed(),
          onError: (Object _) {
            _markClosed();
          },
        )
        .ignore();
  }

  final Socket _socket;
  final _closed = Completer<void>();

  /// Completes when the connection is closed, by either side.
  Future<void> get closed => _closed.future;

  /// Whether the connection is closed.
  bool get isClosed => _closed.isCompleted;

  /// Writes [text] as UTF-8 and flushes it, in writes of [chunkBytes] bytes
  /// (0 = one write). Does nothing once the connection is closed.
  Future<void> write(String text, {int chunkBytes = 0}) =>
      writeBytes(utf8.encode(text), chunkBytes: chunkBytes);

  /// Writes [bytes] and flushes them; see [write].
  Future<void> writeBytes(List<int> bytes, {int chunkBytes = 0}) async {
    final size = chunkBytes <= 0 ? bytes.length : chunkBytes;
    for (var start = 0; start < bytes.length; start += size) {
      if (isClosed) {
        return;
      }
      final end = start + size > bytes.length ? bytes.length : start + size;
      try {
        _socket.add(bytes.sublist(start, end));
        await _socket.flush();
      } on Object {
        _markClosed();
        return;
      }
    }
  }

  /// Ends the body cleanly (the client sees the end of the stream).
  Future<void> end() async {
    if (isClosed) {
      return;
    }
    try {
      await _socket.flush();
      await _socket.close();
    } on Object {
      // Already gone.
    }
    _markClosed();
  }

  /// Cuts the connection abruptly, as a crashed server or a lost network.
  void drop() {
    _socket.destroy();
    _markClosed();
  }

  void _markClosed() {
    if (!_closed.isCompleted) {
      _closed.complete();
    }
  }
}
