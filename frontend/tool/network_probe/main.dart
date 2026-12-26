// Network probe (ticket F1, #23): a dev-only page that drives the HTTP data
// layer in a real browser and shows when each event arrives.
//
// It proves that POST /chat streams token by token through `fetch` (each
// line carries the milliseconds since the message was sent) and that the
// staff feed (/events) reconnects by itself. Run it against the scripted
// server, then open http://localhost:8090:
//
//   dart run tool/scripted_api_server.dart
//   flutter run -d web-server --web-port 8090 -t tool/network_probe/main.dart \
//     --dart-define=API_BASE_URL=http://127.0.0.1:8787
//
// Every line is also printed to the browser console. Demo with fictional
// data.
import 'dart:async';

import 'package:barber_house_demo/core/network/api_client.dart';
import 'package:barber_house_demo/core/network/api_endpoint.dart';
import 'package:barber_house_demo/core/network/http_client_factory.dart';
import 'package:barber_house_demo/features/chat/data/http_chat_repository.dart';
import 'package:barber_house_demo/features/chat/domain/chat_event.dart';
import 'package:barber_house_demo/features/staff_panel/data/http_staff_repository.dart';
import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  SemanticsBinding.instance.ensureSemantics();
  runApp(const MaterialApp(home: _ProbePage()));
}

const _messages = [
  'Hi! What time do you open on Saturday, and how much is a haircut?',
  'Can I book a haircut for tomorrow afternoon?',
  '3 pm, please. My name is Alex Demo.',
  'Last time was bad. I want a refund.',
  'Thanks!',
];

class _ProbePage extends StatefulWidget {
  const _ProbePage();

  @override
  State<_ProbePage> createState() => _ProbePageState();
}

class _ProbePageState extends State<_ProbePage> {
  late final ApiClient _api;
  late final HttpChatRepository _chat;
  late final HttpStaffRepository _staff;
  final _subscriptions = <StreamSubscription<Object>>[];
  final _feedClock = Stopwatch()..start();
  final _log = <String>[];
  var _running = false;

  @override
  void initState() {
    super.initState();
    _api = ApiClient(
      endpoint: ApiEndpoint.fromBaseUrl(
        const String.fromEnvironment('API_BASE_URL'),
      ),
      httpClient: createApiHttpClient(),
    );
    _chat = HttpChatRepository(_api);
    _staff = HttpStaffRepository(_api);
    _write('API: ${_api.endpoint.base}');
    _subscriptions
      ..add(_staff.watchStatus().listen((s) => _feed('status ${s.name}')))
      ..add(
        _staff.watchAppointments().listen(
          (list) => _feed(
            'appointments [${list.map((a) => a.confirmationId).join(', ')}]',
          ),
        ),
      )
      ..add(
        _staff.watchHandoffs().listen(
          (list) =>
              _feed('handoffs [${list.map((h) => h.handoffId).join(', ')}]'),
        ),
      );
  }

  @override
  void dispose() {
    for (final subscription in _subscriptions) {
      unawaited(subscription.cancel());
    }
    _staff.dispose();
    _chat.dispose();
    _api.close();
    super.dispose();
  }

  void _write(String line) {
    debugPrint('[probe] $line');
    setState(() => _log.add(line));
  }

  void _feed(String line) =>
      _write('[feed +${_feedClock.elapsedMilliseconds} ms] $line');

  /// Asks the scripted server to cut every /events connection.
  Future<void> _dropEvents() async {
    final client = createApiHttpClient();
    try {
      final response = await client.post(
        _api.endpoint.resolve('/_dev/drop-events'),
      );
      _feed('server dropped /events: ${response.body}');
    } on Object catch (error) {
      _feed('drop request failed: $error');
    } finally {
      client.close();
    }
  }

  Future<void> _runChat() async {
    setState(() => _running = true);
    for (final message in _messages) {
      _write('> $message');
      final clock = Stopwatch()..start();
      await for (final event in _chat.send('demo-session', message)) {
        final at = '+${clock.elapsedMilliseconds} ms'.padLeft(9);
        _write('$at  ${_describe(event)}');
      }
    }
    setState(() => _running = false);
  }

  String _describe(ChatEvent event) => switch (event) {
    TypingEvent() => 'typing',
    ToolEvent(:final name, :final status) => 'tool $name ${status.name}',
    AppointmentEvent(:final card) => 'appointment ${card.confirmationId}',
    HandoffEvent(:final card) => 'handoff ${card.handoffId}',
    TokenEvent(:final text) => 'token "$text"',
    DoneEvent() => 'done',
    ErrorEvent(:final code, :final message) => 'error $code: $message',
  };

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('F1 network probe (dev only)')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              spacing: 12,
              children: [
                Semantics(
                  identifier: 'probe-run-chat',
                  child: FilledButton(
                    onPressed: _running ? null : _runChat,
                    child: const Text('Run the chat flow'),
                  ),
                ),
                Semantics(
                  identifier: 'probe-drop-events',
                  child: OutlinedButton(
                    onPressed: _dropEvents,
                    child: const Text('Drop /events (server)'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            Expanded(
              child: Semantics(
                identifier: 'probe-log',
                child: ListView(
                  children: [
                    for (final line in _log)
                      Text(
                        line,
                        style: const TextStyle(fontFamily: 'monospace'),
                      ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
