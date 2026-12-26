import 'package:barber_house_demo/features/chat/domain/chat_event.dart';
import 'package:flutter_test/flutter_test.dart';

/// Compile-time proof that a switch over [ChatEvent] is exhaustive: adding a
/// subtype without handling it here breaks the build.
String describe(ChatEvent event) => switch (event) {
  TypingEvent() => 'typing',
  TokenEvent(:final text) => 'token:$text',
  ToolEvent(:final name, :final status) => 'tool:$name:${status.name}',
  AppointmentEvent() => 'appointment',
  HandoffEvent() => 'handoff',
  DoneEvent() => 'done',
  ErrorEvent(:final code) => 'error:$code',
};

void main() {
  test('events compare by value', () {
    expect(const TokenEvent('hi'), const TokenEvent('hi'));
    expect(const TokenEvent('hi'), isNot(const TokenEvent('ho')));
    expect(
      const ToolEvent(name: 'get_free_slots', status: ToolStatus.running),
      const ToolEvent(name: 'get_free_slots', status: ToolStatus.running),
    );
  });

  test('a switch covers every event type', () {
    expect(describe(const TypingEvent()), 'typing');
    expect(describe(const ErrorEvent(code: 'x', message: 'y')), 'error:x');
    expect(
      describe(
        const ToolEvent(name: 'book_appointment', status: ToolStatus.error),
      ),
      'tool:book_appointment:error',
    );
  });
}
