import 'package:barber_house_demo/core/contract/card_json.dart';
import 'package:barber_house_demo/core/domain/appointment_card.dart';
import 'package:barber_house_demo/core/domain/handoff_card.dart';
import 'package:barber_house_demo/core/time/business_time.dart';
import 'package:barber_house_demo/features/chat/data/chat_event_json.dart';
import 'package:barber_house_demo/features/chat/domain/chat_event.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/fixtures.dart';

void main() {
  group('CardJson', () {
    test('reads panel/appointments.json', () {
      final card = CardJson.appointmentList(
        readFixtureJson('panel/appointments.json'),
      ).single;

      expect(card.confirmationId, 'apt_0001');
      expect(card.customerName, 'Alex Demo');
      expect(card.service, 'Haircut');
      expect(card.startAt, DateTime.utc(2026, 6, 19, 22));
      expect(card.duration, const Duration(minutes: 30));
      expect(card.priceUsd, 25);
      expect(card.status, AppointmentStatus.booked);
      final wall = BusinessTime.phoenix.wall(card.startAt);
      expect((wall.hour, wall.minute, wall.day), (15, 0, 19));
    });

    test('reads panel/handoffs.json', () {
      final card = CardJson.handoffList(readFixtureJson('panel/handoffs.json'))
          .single;

      expect(card.handoffId, 'ho_0001');
      expect(card.customerName, 'Alex Demo');
      expect(card.reason, HandoffReason.refund);
      expect(card.summary, contains('requests a refund'));
      expect(card.createdAt, DateTime.utc(2026, 6, 18, 20, 0, 5));
      expect(card.status, HandoffStatus.queued);
    });

    test('accepts a handoff without a customer name', () {
      final card = CardJson.handoff({
        'handoff_id': 'ho_0002',
        'customer_name': null,
        'reason': 'out_of_scope',
        'summary': 'Asked for a tattoo.',
        'created_at': '2026-06-18T13:01:00-07:00',
        'status': 'queued',
      });

      expect(card.customerName, isNull);
      expect(card.reason, HandoffReason.outOfScope);
    });

    test('rejects payloads outside the contract', () {
      final base = {
        'handoff_id': 'ho_0002',
        'customer_name': 'A',
        'reason': 'refund',
        'summary': 'x',
        'created_at': '2026-06-18T13:01:00-07:00',
        'status': 'queued',
      };
      expect(
        () => CardJson.handoff({...base, 'reason': 'discount'}),
        throwsFormatException,
      );
      expect(
        () => CardJson.handoff({...base, 'summary': ''}),
        throwsFormatException,
      );
      expect(
        () => CardJson.handoff({...base, 'created_at': '2026-06-18T13:01:00'}),
        throwsFormatException,
      );
    });
  });

  group('ChatEventJson', () {
    test('reads every event of the refund fixture', () {
      final events = readFixtureEvents('chat/04_refund_handoff.events.json');

      expect(events.whereType<ToolEvent>().map((e) => e.status), [
        ToolStatus.running,
        ToolStatus.ok,
      ]);
      expect(events.whereType<HandoffEvent>().single.card.handoffId, 'ho_0001');
    });

    test('reads the terminal error event', () {
      expect(
        ChatEventJson.fromSse('error', {
          'code': 'upstream_error',
          'message': 'Something went wrong.',
        }),
        const ErrorEvent(
          code: 'upstream_error',
          message: 'Something went wrong.',
        ),
      );
    });

    test('rejects unknown events and statuses', () {
      expect(() => ChatEventJson.fromSse('ping', {}), throwsFormatException);
      expect(
        () => ChatEventJson.fromSse('tool', {'name': 'x', 'status': 'started'}),
        throwsFormatException,
      );
    });
  });
}
