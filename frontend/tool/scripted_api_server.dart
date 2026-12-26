// Scripted API server for QA in the browser (ticket F1, #23).
//
// Plays docs/api-contract.md from contracts/fixtures: POST /chat streams the
// section 3 replies one SSE event at a time, GET /events pushes the cards the
// chat creates, GET /appointments and GET /handoffs return the panel state.
// Demo with fictional data.
//
//   dart run tool/scripted_api_server.dart [--port=8787] [--delay-ms=350]
//
// Dev-only routes for QA:
//   POST /_dev/drop-events   cuts every open /events connection abruptly
//   POST /_dev/reset         empties the panel state
import 'dart:async';
import 'dart:io';

import '../test/support/fake_api_server.dart';

Future<void> main(List<String> args) async {
  final options = {
    for (final arg in args)
      if (arg.startsWith('--') && arg.contains('='))
        arg.substring(2, arg.indexOf('=')): arg.substring(arg.indexOf('=') + 1),
  };
  final port = int.parse(options['port'] ?? '8787');
  final delay = Duration(milliseconds: int.parse(options['delay-ms'] ?? '350'));
  final fixtures = Directory.fromUri(
    Platform.script.resolve('../../contracts/fixtures/'),
  );

  final server = await FakeApiServer.start(
    fixturesDir: fixtures,
    port: port,
    cors: true,
  );
  server
    ..chatEventDelay = delay
    ..heartbeatInterval = const Duration(seconds: 15)
    ..handlers['POST /_dev/drop-events'] = (request) {
      final dropped = server.eventStreams.length;
      server.dropEvents();
      stdout.writeln('Dropped $dropped /events connection(s).');
      return request.json(200, {'dropped': dropped});
    }
    ..handlers['POST /_dev/reset'] = (request) {
      server
        ..appointments.clear()
        ..handoffs.clear();
      return request.json(200, {'reset': true});
    };

  var lastConnections = 0;
  Timer.periodic(const Duration(milliseconds: 200), (_) {
    if (server.eventsConnections != lastConnections) {
      lastConnections = server.eventsConnections;
      stdout.writeln(
        '/events connection #$lastConnections opened '
        '(${server.eventStreams.length} open).',
      );
    }
  });

  stdout
    ..writeln('Scripted API (demo with fictional data) on ${server.baseUrl}')
    ..writeln('Chat event delay: ${delay.inMilliseconds} ms. Ctrl-C to stop.');
  await ProcessSignal.sigint.watch().first;
  await server.close();
  exit(0);
}
