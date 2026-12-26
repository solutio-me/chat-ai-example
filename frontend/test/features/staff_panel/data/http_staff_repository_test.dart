import 'dart:async';

import 'package:barber_house_demo/core/contract/card_json.dart';
import 'package:barber_house_demo/core/domain/appointment_card.dart';
import 'package:barber_house_demo/core/network/api_client.dart';
import 'package:barber_house_demo/core/network/api_endpoint.dart';
import 'package:barber_house_demo/core/network/backoff.dart';
import 'package:barber_house_demo/features/staff_panel/data/http_staff_repository.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

import '../../../support/fake_api_server.dart';
import '../../../support/fixtures.dart';

/// Collects what a stream emits and lets a test wait for a condition.
final class Recorder<T> {
  Recorder(Stream<T> stream) {
    _subscription = stream.listen((value) {
      values.add(value);
      _changes.add(null);
    });
  }

  final values = <T>[];
  final _changes = StreamController<void>.broadcast();
  late final StreamSubscription<T> _subscription;

  T get last => values.last;

  /// Waits until [test] holds for the last value.
  Future<T> waitFor(
    bool Function(T value) test, {
    Duration timeout = const Duration(seconds: 3),
  }) async {
    if (values.isNotEmpty && test(values.last)) {
      return values.last;
    }
    await _changes.stream.firstWhere((_) => test(values.last)).timeout(timeout);
    return values.last;
  }

  Future<void> cancel() async {
    await _subscription.cancel();
    await _changes.close();
  }
}

void main() {
  late FakeApiServer server;
  late ApiClient api;
  late HttpStaffRepository repository;
  final recorders = <Recorder<Object?>>[];

  final panelAppointments =
      readFixtureJson('panel/appointments.json')! as Map<String, Object?>;
  final panelHandoffs =
      readFixtureJson('panel/handoffs.json')! as Map<String, Object?>;
  final bookedCard = (panelAppointments['appointments']! as List).single;
  final handoffCard = (panelHandoffs['handoffs']! as List).single;

  Map<String, Object?> appointmentJson(String id, String startAt) => {
    ...bookedCard as Map<String, Object?>,
    'confirmation_id': id,
    'start_at': startAt,
    'end_at': startAt.replaceFirst(':00:00', ':30:00'),
  };

  Map<String, Object?> handoffJson(String id, String createdAt) => {
    ...handoffCard as Map<String, Object?>,
    'handoff_id': id,
    'created_at': createdAt,
  };

  Recorder<T> record<T>(Stream<T> stream) {
    final recorder = Recorder(stream);
    recorders.add(recorder as Recorder<Object?>);
    return recorder;
  }

  ApiClient clientFor(Duration idleTimeout) => ApiClient(
    endpoint: ApiEndpoint.fromBaseUrl(server.baseUrl.toString()),
    httpClient: http.Client(),
    requestTimeout: const Duration(seconds: 2),
    idleTimeout: idleTimeout,
  );

  HttpStaffRepository repositoryFor(ApiClient client) => HttpStaffRepository(
    client,
    backoff: Backoff(
      initial: const Duration(milliseconds: 20),
      max: const Duration(milliseconds: 80),
    ),
  );

  setUp(() async {
    server = await FakeApiServer.start(fixturesDir: fixturesDir);
    api = clientFor(const Duration(seconds: 5));
    repository = repositoryFor(api);
  });

  tearDown(() async {
    for (final recorder in recorders) {
      await recorder.cancel();
    }
    recorders.clear();
    repository.dispose();
    api.close();
    await server.close();
  });

  test('loads both lists, then goes live', () async {
    server
      ..appointments.add(bookedCard)
      ..handoffs.add(handoffCard);

    final status = record(repository.watchStatus());
    final appointments = record(repository.watchAppointments());
    final handoffs = record(repository.watchHandoffs());

    await status.waitFor((s) => s == StaffFeedStatus.live);
    expect(status.values.first, StaffFeedStatus.connecting);
    expect(
      appointments.last,
      CardJson.appointmentList(readFixtureJson('panel/appointments.json')),
    );
    expect(
      handoffs.last,
      CardJson.handoffList(readFixtureJson('panel/handoffs.json')),
    );
    expect(server.eventsConnections, 1, reason: 'one /events for all');
  });

  test('cards streamed on /events update the lists in order', () async {
    final appointments = record(repository.watchAppointments());
    final handoffs = record(repository.watchHandoffs());
    await server.eventsConnection(1);
    await appointments.waitFor((list) => list.isEmpty);

    await server.publish('appointment', {
      'card': appointmentJson('apt_0002', '2026-06-19T16:00:00-07:00'),
    });
    await server.publish('appointment', {
      'card': appointmentJson('apt_0001', '2026-06-19T15:00:00-07:00'),
    });
    await appointments.waitFor((list) => list.length == 2);
    expect(appointments.last.map((a) => a.confirmationId), [
      'apt_0001',
      'apt_0002',
    ]);

    await server.publish('handoff', {
      'card': handoffJson('ho_0001', '2026-06-18T13:00:05-07:00'),
    });
    await server.publish('handoff', {
      'card': handoffJson('ho_0002', '2026-06-18T13:10:00-07:00'),
    });
    await handoffs.waitFor((list) => list.length == 2);
    expect(handoffs.last.map((h) => h.handoffId), ['ho_0002', 'ho_0001']);
  });

  test('a card seen again replaces the old one instead of doubling', () async {
    server.appointments.add(bookedCard);
    final appointments = record(repository.watchAppointments());
    await appointments.waitFor((list) => list.length == 1);

    await server.publish('appointment', {
      'card': {...bookedCard as Map<String, Object?>, 'status': 'cancelled'},
    });
    final updated = await appointments.waitFor(
      (list) => list.single.status == AppointmentStatus.cancelled,
    );
    expect(updated, hasLength(1));
  });

  test('events sent while the lists load are not lost', () async {
    final loading = Completer<void>();
    server.handlers['GET /handoffs'] = (request) async {
      await loading.future;
      await request.json(200, {'handoffs': <Object?>[]});
    };

    final handoffs = record(repository.watchHandoffs());
    await server.eventsConnection(1);
    await server.publish('handoff', {
      'card': handoffJson('ho_0001', '2026-06-18T13:00:05-07:00'),
    });
    await Future<void>.delayed(const Duration(milliseconds: 50));
    loading.complete();

    final list = await handoffs.waitFor((list) => list.isNotEmpty);
    expect(list.single.handoffId, 'ho_0001');
  });

  test('a dropped connection reconnects by itself and reloads', () async {
    final status = record(repository.watchStatus());
    final appointments = record(repository.watchAppointments());
    await status.waitFor((s) => s == StaffFeedStatus.live);

    // Booked while the panel was offline: only the reload can show it.
    server.dropEvents();
    server.appointments.add(bookedCard);
    await status.waitFor((s) => s == StaffFeedStatus.reconnecting);
    await server.eventsConnection(2);
    await status.waitFor((s) => s == StaffFeedStatus.live);
    expect(appointments.last.single.confirmationId, 'apt_0001');

    await server.publish('handoff', {
      'card': handoffJson('ho_0001', '2026-06-18T13:00:05-07:00'),
    });
    final handoffs = record(repository.watchHandoffs());
    await handoffs.waitFor((list) => list.length == 1);
    expect(server.eventsConnections, 2);
  });

  test('a clean end of the stream also reconnects', () async {
    final status = record(repository.watchStatus());
    await status.waitFor((s) => s == StaffFeedStatus.live);

    await server.eventStreams.single.end();
    await server.eventsConnection(2);
    await status.waitFor((s) => s == StaffFeedStatus.live);
  });

  test('keeps retrying while the server is down', () async {
    var attempts = 0;
    server.handlers['GET /events'] = (request) async {
      attempts++;
      if (attempts < 4) {
        await request.json(503, {
          'error': {'code': 'internal_error', 'message': 'Down.'},
        });
        return;
      }
      await server.openEvents(request);
    };

    final status = record(repository.watchStatus());
    await status.waitFor((s) => s == StaffFeedStatus.live);
    expect(attempts, 4);
    expect(status.values, [
      StaffFeedStatus.connecting,
      StaffFeedStatus.reconnecting,
      StaffFeedStatus.live,
    ]);
  });

  test('a list that fails to load is retried too', () async {
    var calls = 0;
    server.handlers['GET /appointments'] = (request) {
      calls++;
      return calls == 1
          ? request.text(500, 'oops')
          : request.json(200, {
              'appointments': [bookedCard],
            });
    };

    final appointments = record(repository.watchAppointments());
    await appointments.waitFor((list) => list.length == 1);
    expect(server.eventsConnections, 2);
  });

  test('a drop while the lists load reconnects without waiting', () async {
    var calls = 0;
    server.handlers['GET /handoffs'] = (request) async {
      calls++;
      if (calls == 1) {
        await request.hang(const Duration(seconds: 5));
        return;
      }
      await request.json(200, {'handoffs': <Object?>[]});
    };

    final status = record(repository.watchStatus());
    await server.eventsConnection(1);
    await Future<void>.delayed(const Duration(milliseconds: 50));
    server.dropEvents();

    await status
        .waitFor((s) => s == StaffFeedStatus.live)
        .timeout(const Duration(seconds: 1));
    expect(server.eventsConnections, 2);
    expect(calls, 2);
  });

  test('too many events while the lists load start over', () async {
    final loading = Completer<void>();
    var calls = 0;
    server.handlers['GET /handoffs'] = (request) async {
      calls++;
      if (calls == 1) {
        await loading.future;
      }
      await request.json(200, {'handoffs': <Object?>[]});
    };

    final status = record(repository.watchStatus());
    await server.eventsConnection(1);
    for (var i = 0; i <= HttpStaffRepository.maxEarlyEvents; i++) {
      await server.publish('ping', {'n': i});
    }
    await server.eventsConnection(2);
    loading.complete();
    await status.waitFor((s) => s == StaffFeedStatus.live);
    expect(server.eventsConnections, 2);
  });

  test('a silent stream is treated as dead; heartbeats keep it', () async {
    final impatient = clientFor(const Duration(milliseconds: 200));
    final feed = repositoryFor(impatient);
    addTearDown(() {
      feed.dispose();
      impatient.close();
    });

    server.heartbeatInterval = const Duration(milliseconds: 60);
    final status = record(feed.watchStatus());
    await status.waitFor((s) => s == StaffFeedStatus.live);
    await Future<void>.delayed(const Duration(milliseconds: 500));
    expect(server.eventsConnections, 1, reason: 'heartbeats keep it open');

    server.heartbeatInterval = Duration.zero;
    server.dropEvents();
    await server.eventsConnection(2);
    await server.eventsConnection(3).timeout(const Duration(seconds: 2));
  });

  test('a malformed event forces a reload instead of a wrong list', () async {
    final handoffs = record(repository.watchHandoffs());
    await handoffs.waitFor((list) => list.isEmpty);
    server.handoffs.add(handoffCard);

    await server.publish('handoff', {
      'card': {'handoff_id': 'ho_9999'},
    });
    await server.eventsConnection(2);
    final list = await handoffs.waitFor((list) => list.isNotEmpty);
    expect(list.single.handoffId, 'ho_0001');
  });

  test('a new watcher gets the current lists at once', () async {
    server.handoffs.add(handoffCard);
    final first = record(repository.watchHandoffs());
    await first.waitFor((list) => list.isNotEmpty);

    final late = await repository.watchHandoffs().first.timeout(
      const Duration(milliseconds: 100),
    );
    expect(late, first.last);
    expect(server.eventsConnections, 1);
  });

  test('the last watcher leaving closes the connection for good', () async {
    final handoffs = record(repository.watchHandoffs());
    final writer = await server.eventsConnection(1);
    await handoffs.waitFor((list) => list.isEmpty);

    await handoffs.cancel();
    recorders.remove(handoffs);
    await writer.closed.timeout(const Duration(seconds: 2));
    await Future<void>.delayed(const Duration(milliseconds: 200));
    expect(server.eventsConnections, 1, reason: 'no reconnection');
  });

  test('dispose ends the watcher streams', () async {
    final done = repository.watchHandoffs().toList();
    await server.eventsConnection(1);
    repository.dispose();
    await done.timeout(const Duration(seconds: 2));
  });

  test('lists are read-only snapshots', () async {
    final handoffs = record(repository.watchHandoffs());
    final list = await handoffs.waitFor((_) => true);
    expect(
      () => list.add(CardJson.handoff(handoffCard)),
      throwsUnsupportedError,
    );
  });
}
