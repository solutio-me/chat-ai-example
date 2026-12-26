import 'package:barber_house_demo/app/fake/scripted_backend.dart';
import 'package:barber_house_demo/core/config/app_config.dart';
import 'package:barber_house_demo/core/domain/appointment_card.dart';
import 'package:barber_house_demo/core/domain/handoff_card.dart';
import 'package:barber_house_demo/features/chat/domain/chat_event.dart';
import 'package:flutter_test/flutter_test.dart';

/// Behaviour beyond the fixtures (those are covered by
/// test/contract/scripted_backend_fixtures_test.dart).
ScriptedBackend newBackend({bool seed = true}) => ScriptedBackend(
  now: DateTime.parse(AppConfig.defaultDemoNow),
  tokenDelay: Duration.zero,
  stepDelay: Duration.zero,
  seed: seed,
);

String textOf(List<ChatEvent> events) =>
    events.whereType<TokenEvent>().map((e) => e.text).join();

void main() {
  test('refuses the seeded 2 PM slot with a tool error', () async {
    final backend = newBackend();
    await backend.reply('s1', 'Can I book a haircut tomorrow?').drain<void>();
    final events = await backend.reply('s1', '2 pm please').toList();

    expect(events.whereType<ToolEvent>().last.status, ToolStatus.error);
    expect(events.whereType<AppointmentEvent>(), isEmpty);
    expect(textOf(events), contains('2:00 PM is not available'));
    await backend.dispose();
  });

  test('never books two overlapping haircuts', () async {
    final backend = newBackend();
    await backend.reply('a', 'book a haircut tomorrow at 3 pm').drain<void>();
    final second = await backend.reply('b', 'book tomorrow at 3 pm').toList();

    expect(second.whereType<AppointmentEvent>(), isEmpty);
    expect(await backend.watchAppointments().first, hasLength(1));
    await backend.dispose();
  });

  test('offers the next free slots once 3 PM is taken', () async {
    final backend = newBackend();
    await backend.reply('a', 'book a haircut tomorrow at 3 pm').drain<void>();
    final events = await backend.reply('b', 'Can I book a haircut?').toList();

    expect(textOf(events), contains('2:30 PM or 3:30 PM'));
    await backend.dispose();
  });

  test('hands a complaint off without a name', () async {
    final backend = newBackend();
    final events = await backend.reply('s1', 'I want to complain').toList();
    final card = events.whereType<HandoffEvent>().single.card;

    expect(card.reason, HandoffReason.complaint);
    expect(card.customerName, isNull);
    expect(card.summary, startsWith('The customer has a complaint'));
    await backend.dispose();
  });

  test('answers an unknown question without inventing', () async {
    final backend = newBackend();
    final events = await backend.reply('s1', 'Do you do tattoos?').toList();

    expect(events.whereType<ToolEvent>(), isEmpty);
    expect(textOf(events), contains('ask a person from our team'));
    await backend.dispose();
  });

  test('reports an empty message as invalid_request, before typing', () async {
    final backend = newBackend();
    final events = await backend.reply('s1', '   ').toList();

    expect(events, const [
      ErrorEvent(code: 'invalid_request', message: 'Please type a message.'),
    ]);
    await backend.dispose();
  });

  test('staff streams emit the current state, then every change', () async {
    final backend = newBackend(seed: false);
    final emitted = <List<AppointmentCard>>[];
    final sub = backend.watchAppointments().listen(emitted.add);

    await backend.reply('s1', 'book a haircut tomorrow at 3 pm').drain<void>();
    await pumpEventQueue();

    expect(emitted.map((list) => list.length), [0, 1]);
    await sub.cancel();
    await backend.dispose();
  });

  test('a reply after dispose does not throw', () async {
    final backend = newBackend();
    await backend.dispose();
    final events = await backend
        .reply('s1', 'book a haircut tomorrow at 3 pm')
        .toList();

    expect(events.whereType<AppointmentEvent>(), hasLength(1));
  });
}
