import 'package:barber_house_demo/app/fake/scripted_backend.dart';
import 'package:barber_house_demo/core/config/app_config.dart';
import 'package:barber_house_demo/core/contract/card_json.dart';
import 'package:barber_house_demo/features/chat/domain/chat_event.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/fixtures.dart';

/// The scripted backend must replay `contracts/fixtures/chat` exactly, so the
/// scripted mode and the real API show the same conversation (F5).
void main() {
  late ScriptedBackend backend;

  setUp(() {
    backend = ScriptedBackend(
      now: DateTime.parse(AppConfig.defaultDemoNow),
      tokenDelay: Duration.zero,
      stepDelay: Duration.zero,
    );
  });

  tearDown(() => backend.dispose());

  test('fixtures cover the section 3 flow', () {
    expect(fixtureChatTurns().map((t) => t.$1), [
      '01_hours_and_price',
      '02_free_slots',
      '03_book',
      '04_refund_handoff',
      '06_thanks',
    ]);
  });

  test('every chat turn emits the events of its fixture', () async {
    for (final (name, message) in fixtureChatTurns()) {
      final actual = await backend.reply('demo-session', message).toList();
      final expected = readFixtureEvents('chat/$name.events.json');
      expect(actual, expected, reason: name);
    }
  });

  test('the staff panel ends the flow as panel/*.json', () async {
    for (final (_, message) in fixtureChatTurns()) {
      await backend.reply('demo-session', message).drain<void>();
    }

    expect(
      await backend.watchAppointments().first,
      CardJson.appointmentList(readFixtureJson('panel/appointments.json')),
    );
    expect(
      await backend.watchHandoffs().first,
      CardJson.handoffList(readFixtureJson('panel/handoffs.json')),
    );
  });

  test('fixture turns follow the contract order', () {
    for (final (name, _) in fixtureChatTurns()) {
      final events = readFixtureEvents('chat/$name.events.json');
      expect(events.first, const TypingEvent(), reason: name);
      expect(events.last, const DoneEvent(), reason: name);
      final firstToken = events.indexWhere((e) => e is TokenEvent);
      final lastNonToken = events.lastIndexWhere(
        (e) => e is ToolEvent || e is AppointmentEvent || e is HandoffEvent,
      );
      expect(lastNonToken, lessThan(firstToken), reason: name);
    }
  });
}
