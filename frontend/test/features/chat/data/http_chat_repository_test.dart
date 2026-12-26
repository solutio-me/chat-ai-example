import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:barber_house_demo/core/network/api_client.dart';
import 'package:barber_house_demo/core/network/api_endpoint.dart';
import 'package:barber_house_demo/core/network/api_failure.dart';
import 'package:barber_house_demo/features/chat/data/http_chat_repository.dart';
import 'package:barber_house_demo/features/chat/domain/chat_event.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

import '../../../support/fake_api_server.dart';
import '../../../support/fixtures.dart';

void main() {
  late FakeApiServer server;
  late ApiClient api;
  late HttpChatRepository repository;

  ApiClient clientFor(
    Uri baseUrl, {
    Duration requestTimeout = const Duration(seconds: 5),
    Duration idleTimeout = const Duration(seconds: 5),
  }) => ApiClient(
    endpoint: ApiEndpoint.fromBaseUrl(baseUrl.toString()),
    httpClient: http.Client(),
    requestTimeout: requestTimeout,
    idleTimeout: idleTimeout,
  );

  setUp(() async {
    server = await FakeApiServer.start(fixturesDir: fixturesDir);
    api = clientFor(server.baseUrl);
    repository = HttpChatRepository(api);
  });

  tearDown(() async {
    repository.dispose();
    api.close();
    await server.close();
  });

  /// Swaps the chat route for one that streams [frames] (raw SSE text).
  void serveChat(Future<void> Function(SseWriter writer) script) {
    server.handlers['POST /chat'] = (request) async {
      final writer = await request.openSse();
      await script(writer);
    };
  }

  test('posts the session and message of the contract', () async {
    await repository.send('demo-session', 'Thanks!').drain<void>();

    final request = server.requests.single;
    expect(request.method, 'POST');
    expect(request.path, '/chat');
    expect(request.headers.contentType?.mimeType, 'application/json');
    expect(request.headers.value('accept'), 'text/event-stream');
    expect(jsonDecode(request.body), {
      'session_id': 'demo-session',
      'message': 'Thanks!',
    });
  });

  test('every turn of the flow emits the events of its fixture', () async {
    for (final chunkBytes in [0, 1, 7]) {
      server.chatChunkBytes = chunkBytes;
      for (final (name, message) in fixtureChatTurns()) {
        expect(
          await repository.send('demo-session', message).toList(),
          readFixtureEvents('chat/$name.events.json'),
          reason: '$name, writes of $chunkBytes bytes',
        );
      }
    }
  });

  test('delivers each event as soon as it arrives', () async {
    final release = Completer<void>();
    serveChat((writer) async {
      await writer.write('event: typing\ndata: {}\n\n');
      await writer.write('event: token\ndata: {"text": "first "}\n\n');
      await release.future;
      await writer.write('event: token\ndata: {"text": "second"}\n\n');
      await writer.write('event: done\ndata: {}\n\n');
      await writer.end();
    });

    final events = <ChatEvent>[];
    final firstToken = Completer<void>();
    final done = repository.send('demo-session', 'Hi').listen((event) {
      events.add(event);
      if (event is TokenEvent && !firstToken.isCompleted) {
        firstToken.complete();
      }
    }).asFuture<void>();

    await firstToken.future.timeout(const Duration(seconds: 2));
    expect(events, [const TypingEvent(), const TokenEvent('first ')]);
    release.complete();
    await done;
    expect(events.last, const DoneEvent());
  });

  test('an error event ends the reply', () async {
    serveChat((writer) async {
      final sse = File('${fixturesDir.path}/errors/chat_upstream_error.sse')
          .readAsStringSync();
      await writer.write(sse);
      await writer.end();
    });

    expect(await repository.send('demo-session', 'Hi').toList(), [
      const TypingEvent(),
      const ErrorEvent(
        code: ApiErrorCode.upstreamError,
        message: 'Something went wrong. Please try again.',
      ),
    ]);
  });

  test(
    'validation errors become an error event with the server text',
    () async {
      final tooLong = await repository
          .send('demo-session', 'x' * 2001)
          .toList();
      expect(tooLong, [
        const ErrorEvent(
          code: ApiErrorCode.messageTooLong,
          message:
              'Your message is too long. Please keep it under 2000 characters.',
        ),
      ]);

      final empty = await repository.send('demo-session', '   ').toList();
      expect(empty.single, isA<ErrorEvent>());
      expect((empty.single as ErrorEvent).code, ApiErrorCode.invalidRequest);
    },
  );

  test('an error status without envelope gets a readable text', () async {
    server.handlers['POST /chat'] = (request) =>
        request.text(502, '<html><body>Bad gateway</body></html>');

    final events = await repository.send('demo-session', 'Hi').toList();
    expect(events, [
      const ErrorEvent(
        code: ApiErrorCode.internalError,
        message: ApiFailureText.generic,
      ),
    ]);
  });

  test('a body that is not an event stream is an invalid response', () async {
    server.handlers['POST /chat'] = (request) => request.json(200, {'ok': 1});

    final events = await repository.send('demo-session', 'Hi').toList();
    expect((events.single as ErrorEvent).code, ApiErrorCode.invalidResponse);
  });

  test('a stream that ends before done is a lost connection', () async {
    serveChat((writer) async {
      await writer.write('event: typing\ndata: {}\n\n');
      await writer.write('event: token\ndata: {"text": "half"}\n\n');
      writer.drop();
    });

    final events = await repository.send('demo-session', 'Hi').toList();
    expect(events.take(2), [const TypingEvent(), const TokenEvent('half')]);
    expect((events.last as ErrorEvent).code, ApiErrorCode.connectionLost);
  });

  test('a clean end before done is a lost connection too', () async {
    serveChat((writer) async {
      await writer.write('event: typing\ndata: {}\n\n');
      await writer.end();
    });

    final events = await repository.send('demo-session', 'Hi').toList();
    expect((events.last as ErrorEvent).code, ApiErrorCode.connectionLost);
  });

  test('a malformed payload ends the reply as an invalid response', () async {
    serveChat((writer) async {
      await writer.write('event: typing\ndata: {}\n\n');
      await writer.write('event: token\ndata: {"text": 42}\n\n');
      await writer.write('event: done\ndata: {}\n\n');
      await writer.end();
    });

    final events = await repository.send('demo-session', 'Hi').toList();
    expect(events, [
      const TypingEvent(),
      const ErrorEvent(
        code: ApiErrorCode.invalidResponse,
        message: ApiFailureText.generic,
      ),
    ]);
  });

  test('ignores events the contract does not define', () async {
    serveChat((writer) async {
      await writer.write(': heartbeat\n\nevent: typing\ndata: {}\n\n');
      await writer.write('event: ping\ndata: whatever\n\n');
      await writer.write('data: no event name\n\n');
      await writer.write('event: done\ndata: {}\n\n');
      await writer.end();
    });

    expect(await repository.send('demo-session', 'Hi').toList(), [
      const TypingEvent(),
      const DoneEvent(),
    ]);
  });

  test('stops reading after done, even if the server keeps going', () async {
    serveChat((writer) async {
      await writer.write(
        'event: typing\ndata: {}\n\nevent: done\ndata: {}\n\n',
      );
      await writer.write('event: token\ndata: {"text": "late"}\n\n');
      await writer.end();
    });

    expect(await repository.send('demo-session', 'Hi').toList(), [
      const TypingEvent(),
      const DoneEvent(),
    ]);
  });

  test('an unreachable server is a network error', () async {
    final closed = await ServerSocket.bind(InternetAddress.loopbackIPv4, 0);
    final port = closed.port;
    await closed.close();
    final offline = clientFor(Uri.parse('http://127.0.0.1:$port'));
    addTearDown(offline.close);

    final events = await HttpChatRepository(offline)
        .send('demo-session', 'Hi')
        .toList();
    expect(events, [
      const ErrorEvent(
        code: ApiErrorCode.network,
        message:
            "Can't reach the Barber House assistant right now. "
            'Check your connection and try again.',
      ),
    ]);
  });

  test('no answer within the request timeout is a timeout', () async {
    server.handlers['POST /chat'] = (request) =>
        request.hang(const Duration(seconds: 2));
    final slow = clientFor(
      server.baseUrl,
      requestTimeout: const Duration(milliseconds: 150),
    );
    addTearDown(slow.close);

    final events = await HttpChatRepository(slow)
        .send('demo-session', 'Hi')
        .toList();
    expect((events.single as ErrorEvent).code, ApiErrorCode.timeout);
  });

  test('silence inside the stream is a timeout; heartbeats are not', () async {
    final impatient = clientFor(
      server.baseUrl,
      idleTimeout: const Duration(milliseconds: 200),
    );
    addTearDown(impatient.close);
    final chat = HttpChatRepository(impatient);

    serveChat((writer) async {
      await writer.write('event: typing\ndata: {}\n\n');
      for (var i = 0; i < 6; i++) {
        await Future<void>.delayed(const Duration(milliseconds: 80));
        await writer.write(': heartbeat\n\n');
      }
      await writer.write('event: done\ndata: {}\n\n');
      await writer.end();
    });
    expect(await chat.send('demo-session', 'Hi').toList(), [
      const TypingEvent(),
      const DoneEvent(),
    ]);

    serveChat((writer) async {
      await writer.write('event: typing\ndata: {}\n\n');
      await writer.closed;
    });
    final silent = await chat.send('demo-session', 'Hi').toList();
    expect(silent.first, const TypingEvent());
    expect((silent.last as ErrorEvent).code, ApiErrorCode.timeout);
  });

  test('cancelling the subscription aborts the request', () async {
    final opened = Completer<SseWriter>();
    serveChat((writer) async {
      await writer.write('event: typing\ndata: {}\n\n');
      opened.complete(writer);
      await writer.closed;
    });

    final typing = Completer<void>();
    final subscription = repository.send('demo-session', 'Hi').listen((_) {
      if (!typing.isCompleted) {
        typing.complete();
      }
    });
    await typing.future;
    await subscription.cancel();

    final writer = await opened.future;
    await writer.closed.timeout(const Duration(seconds: 2));
    expect(writer.isClosed, isTrue);
  });

  test(
    'a new message in the same session cancels the reply streaming',
    () async {
      final first = Completer<SseWriter>();
      serveChat((writer) async {
        await writer.write('event: typing\ndata: {}\n\n');
        if (!first.isCompleted) {
          first.complete(writer);
          await writer.closed;
          return;
        }
        await writer.write('event: done\ndata: {}\n\n');
        await writer.end();
      });

      final cancelled = <ChatEvent>[];
      final typing = Completer<void>();
      final firstReply = repository.send('demo-session', 'One').listen((event) {
        cancelled.add(event);
        if (!typing.isCompleted) {
          typing.complete();
        }
      }).asFuture<void>();
      final firstWriter = await first.future;
      await typing.future;
      final secondReply = await repository.send('demo-session', 'Two').toList();

      expect(secondReply, [const TypingEvent(), const DoneEvent()]);
      await firstReply;
      expect(cancelled, [
        const TypingEvent(),
        const ErrorEvent(
          code: ApiErrorCode.cancelled,
          message: 'This reply was cancelled.',
        ),
      ]);
      await firstWriter.closed.timeout(const Duration(seconds: 2));
    },
  );

  test('other sessions are not cancelled', () async {
    server.chatEventDelay = const Duration(milliseconds: 20);
    final turns = fixtureChatTurns();
    final results = await Future.wait([
      repository.send('session-a', turns.first.$2).toList(),
      repository.send('session-b', turns.last.$2).toList(),
    ]);
    expect(results[0].last, const DoneEvent());
    expect(results[1].last, const DoneEvent());
  });

  test('dispose cancels the replies still streaming', () async {
    final opened = Completer<void>();
    serveChat((writer) async {
      await writer.write('event: typing\ndata: {}\n\n');
      opened.complete();
      await writer.closed;
    });

    final reply = repository.send('demo-session', 'Hi').toList();
    await opened.future;
    repository.dispose();

    final events = await reply;
    expect((events.last as ErrorEvent).code, ApiErrorCode.cancelled);
  });
}
