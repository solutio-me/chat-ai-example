import 'dart:async';

import 'package:barber_house_demo/app/app.dart';
import 'package:barber_house_demo/app/fake/scripted_backend.dart';
import 'package:barber_house_demo/app/providers.dart';
import 'package:barber_house_demo/core/config/app_config.dart';
import 'package:barber_house_demo/core/domain/appointment_card.dart';
import 'package:barber_house_demo/core/domain/handoff_card.dart';
import 'package:barber_house_demo/core/l10n/app_strings.dart';
import 'package:barber_house_demo/core/theme/app_theme.dart';
import 'package:barber_house_demo/features/chat/chat_providers.dart';
import 'package:barber_house_demo/features/staff_panel/domain/staff_repository.dart';
import 'package:barber_house_demo/features/staff_panel/presentation/staff_panel.dart';
import 'package:barber_house_demo/features/staff_panel/presentation/staff_panel_ids.dart';
import 'package:barber_house_demo/features/staff_panel/staff_providers.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

/// A [StaffRepository] the test feeds by hand.
final class FakeStaffRepository implements StaffRepository {
  final handoffs = StreamController<List<HandoffCard>>.broadcast();
  final appointments = StreamController<List<AppointmentCard>>.broadcast();
  final status = StreamController<StaffFeedStatus>.broadcast();

  int handoffWatches = 0;
  int appointmentWatches = 0;

  @override
  Stream<List<HandoffCard>> watchHandoffs() {
    handoffWatches++;
    return handoffs.stream;
  }

  @override
  Stream<List<AppointmentCard>> watchAppointments() {
    appointmentWatches++;
    return appointments.stream;
  }

  @override
  Stream<StaffFeedStatus> watchStatus() => status.stream;

  Future<void> close() async {
    await handoffs.close();
    await appointments.close();
    await status.close();
  }
}

/// The handoff of the contract fixtures (`panel/handoffs.json`).
HandoffCard handoff({
  String id = 'ho_0001',
  String? name = 'Alex Demo',
  HandoffReason reason = HandoffReason.refund,
  String summary =
      'Customer Alex Demo requests a refund, citing a bad previous visit. '
      'Has a haircut booked for Fri Jun 19, 3:00 PM. '
      'Needs a staff decision on the refund.',
}) => HandoffCard(
  handoffId: id,
  customerName: name,
  reason: reason,
  summary: summary,
  createdAt: DateTime.parse('2026-06-18T13:00:05-07:00'),
);

/// The booking of the contract fixtures (`panel/appointments.json`).
AppointmentCard booking({
  String id = 'apt_0001',
  String name = 'Alex Demo',
  String start = '2026-06-19T15:00:00-07:00',
}) {
  final startAt = DateTime.parse(start);
  return AppointmentCard(
    confirmationId: id,
    customerName: name,
    service: 'Haircut',
    startAt: startAt,
    endAt: startAt.add(const Duration(minutes: 30)),
    priceUsd: 25,
  );
}

const highlight = Duration(seconds: 3);

Future<void> pumpPanel(
  WidgetTester tester,
  FakeStaffRepository repository, {
  Size size = const Size(520, 900),
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    ProviderScope(
      overrides: [staffRepositoryProvider.overrideWithValue(repository)],
      child: MaterialApp(
        theme: AppTheme.light(),
        home: const Scaffold(body: StaffPanel(highlightFor: highlight)),
      ),
    ),
  );
  await tester.pump();
}

/// Emits [handoffs] and [appointments] and lets the panel settle.
Future<void> emit(
  WidgetTester tester,
  FakeStaffRepository repository, {
  List<HandoffCard>? handoffs,
  List<AppointmentCard>? appointments,
}) async {
  if (handoffs != null) {
    repository.handoffs.add(handoffs);
  }
  if (appointments != null) {
    repository.appointments.add(appointments);
  }
  await tester.pumpAndSettle();
}

Finder byId(String id) => find.byKey(ValueKey(id));

void main() {
  late FakeStaffRepository repository;

  setUp(() => repository = FakeStaffRepository());
  tearDown(() => repository.close());

  group('StaffPanel', () {
    testWidgets('shows a spinner until the first data arrives', (tester) async {
      await pumpPanel(tester, repository);

      expect(find.byType(CircularProgressIndicator), findsNWidgets(2));
      expect(find.text('Staff panel'), findsOneWidget);
      expect(find.text('Signed in as Sam (staff)'), findsOneWidget);
    });

    testWidgets('shows clear empty states', (tester) async {
      await pumpPanel(tester, repository);
      await emit(tester, repository, handoffs: [], appointments: []);

      expect(byId(StaffPanelIds.handoffsEmpty), findsOneWidget);
      expect(byId(StaffPanelIds.appointmentsEmpty), findsOneWidget);
      expect(find.text('No handoffs yet'), findsOneWidget);
      expect(find.text('No bookings yet'), findsOneWidget);
      expect(byId(StaffPanelIds.handoffList), findsNothing);
      expect(byId(StaffPanelIds.appointmentList), findsNothing);
    });

    testWidgets('shows one handoff with summary and context', (tester) async {
      await pumpPanel(tester, repository);
      await emit(
        tester,
        repository,
        handoffs: [handoff()],
        appointments: [booking()],
      );

      expect(byId(StaffPanelIds.handoffCard('ho_0001')), findsOneWidget);
      expect(find.text('Refund'), findsOneWidget);
      expect(find.text('Alex Demo'), findsNWidgets(2));
      expect(find.text('1:00 PM'), findsOneWidget);
      expect(find.text('Queued for Sam'), findsOneWidget);
      expect(find.text('AGENT SUMMARY'), findsOneWidget);
      expect(find.textContaining('requests a refund'), findsOneWidget);
      expect(find.text('CONTEXT'), findsOneWidget);
      expect(
        find.text('Booked: Haircut, Fri, Jun 19 · 3:00 PM'),
        findsOneWidget,
      );
      // Technical ids stay out of the recording.
      expect(find.textContaining('ho_0001'), findsNothing);
      // Data already there when the panel opens is not "new".
      expect(find.text(AppStrings.en.newPill), findsNothing);
    });

    testWidgets('shows one booking with service, time and price', (
      tester,
    ) async {
      await pumpPanel(tester, repository);
      await emit(tester, repository, handoffs: [], appointments: [booking()]);

      expect(byId(StaffPanelIds.appointmentCard('apt_0001')), findsOneWidget);
      expect(find.text('Confirmed'), findsOneWidget);
      expect(find.text('Haircut · 30 min'), findsOneWidget);
      expect(find.text('Fri, Jun 19 · 3:00 PM'), findsOneWidget);
      expect(find.text(r'$25'), findsOneWidget);
      // Technical ids stay out of the recording.
      expect(find.textContaining('apt_0001'), findsNothing);
      expect(find.text('FRI'), findsOneWidget);
    });

    testWidgets('lists several items in the order of the repository', (
      tester,
    ) async {
      await pumpPanel(tester, repository, size: const Size(520, 3000));
      await emit(
        tester,
        repository,
        handoffs: [
          handoff(id: 'ho_0003', name: null, reason: HandoffReason.complaint),
          handoff(id: 'ho_0002', name: 'Jordan Sample'),
          handoff(),
        ],
        appointments: [
          booking(),
          booking(
            id: 'apt_0002',
            name: 'Jordan Sample',
            start: '2026-06-19T16:00:00-07:00',
          ),
        ],
      );

      final cards = [
        for (final id in ['ho_0003', 'ho_0002', 'ho_0001'])
          tester.getTopLeft(byId(StaffPanelIds.handoffCard(id))).dy,
      ];
      expect(cards, orderedEquals([...cards]..sort()));
      expect(find.text('Unnamed customer'), findsOneWidget);
      expect(find.text('Complaint'), findsOneWidget);
      // Only the unnamed customer has no booking to link.
      expect(find.text('No booking on file'), findsOneWidget);
      expect(
        find.text('Booked: Haircut, Fri, Jun 19 · 4:00 PM'),
        findsOneWidget,
      );
      expect(byId(StaffPanelIds.appointmentCard('apt_0002')), findsOneWidget);
      expect(
        tester.getTopLeft(byId(StaffPanelIds.appointmentCard('apt_0001'))).dy,
        lessThan(
          tester.getTopLeft(byId(StaffPanelIds.appointmentCard('apt_0002'))).dy,
        ),
      );
    });

    testWidgets('highlights a handoff that arrives while open', (tester) async {
      final handle = tester.ensureSemantics();
      await pumpPanel(tester, repository);
      await emit(tester, repository, handoffs: [], appointments: []);

      await emit(tester, repository, handoffs: [handoff()]);

      expect(byId(StaffPanelIds.handoffsEmpty), findsNothing);
      expect(find.text(AppStrings.en.newPill), findsOneWidget);
      final semantics = tester.getSemantics(
        find.bySemanticsIdentifier(StaffPanelIds.handoffCard('ho_0001')),
      );
      expect(semantics.label, startsWith('New handoff.'));
      expect(semantics.label, contains('requests a refund'));

      // The highlight fades after a while; the card stays.
      await tester.pump(highlight);
      await tester.pumpAndSettle();
      expect(find.text(AppStrings.en.newPill), findsNothing);
      expect(byId(StaffPanelIds.handoffCard('ho_0001')), findsOneWidget);
      handle.dispose();
    });

    testWidgets('highlights only the new item among several', (tester) async {
      await pumpPanel(tester, repository, size: const Size(520, 2000));
      await emit(
        tester,
        repository,
        handoffs: [handoff()],
        appointments: [booking()],
      );

      await emit(
        tester,
        repository,
        appointments: [
          booking(),
          booking(id: 'apt_0002', start: '2026-06-19T17:00:00-07:00'),
        ],
      );

      expect(find.text(AppStrings.en.newPill), findsOneWidget);
      final newPill = find.descendant(
        of: byId(StaffPanelIds.appointmentCard('apt_0002')),
        matching: find.text(AppStrings.en.newPill),
      );
      expect(newPill, findsOneWidget);
      await tester.pump(highlight);
      await tester.pumpAndSettle();
    });

    testWidgets('says inline when live updates drop, keeping the lists', (
      tester,
    ) async {
      await pumpPanel(tester, repository);
      repository.status.add(StaffFeedStatus.live);
      await emit(
        tester,
        repository,
        handoffs: [handoff()],
        appointments: [booking()],
      );
      expect(byId(StaffPanelIds.feedReconnecting), findsNothing);

      repository.status.add(StaffFeedStatus.reconnecting);
      await tester.pumpAndSettle();
      expect(byId(StaffPanelIds.feedReconnecting), findsOneWidget);
      expect(find.text('Live updates paused. Reconnecting…'), findsOneWidget);
      expect(byId(StaffPanelIds.handoffCard('ho_0001')), findsOneWidget);
      expect(byId(StaffPanelIds.appointmentCard('apt_0001')), findsOneWidget);

      repository.status.add(StaffFeedStatus.live);
      await tester.pumpAndSettle();
      expect(byId(StaffPanelIds.feedReconnecting), findsNothing);
    });

    testWidgets('retries the handoffs after an error', (tester) async {
      final handle = tester.ensureSemantics();
      await pumpPanel(tester, repository);
      repository.handoffs.addError(StateError('boom'));
      await emit(tester, repository, appointments: []);

      expect(byId(StaffPanelIds.handoffsError), findsOneWidget);
      expect(find.text('Could not load the handoffs.'), findsOneWidget);
      expect(find.textContaining('boom'), findsNothing);
      final retry = byId(StaffPanelIds.handoffsRetry);
      expect(retry, findsOneWidget);
      expect(
        find.bySemanticsIdentifier(StaffPanelIds.handoffsRetry),
        findsOneWidget,
      );
      expect(repository.handoffWatches, 1);

      await tester.tap(retry);
      await tester.pump();
      expect(repository.handoffWatches, 2);
      await emit(tester, repository, handoffs: [handoff()]);

      expect(byId(StaffPanelIds.handoffsError), findsNothing);
      expect(byId(StaffPanelIds.handoffCard('ho_0001')), findsOneWidget);
      handle.dispose();
    });

    testWidgets('retries the bookings after an error', (tester) async {
      final handle = tester.ensureSemantics();
      await pumpPanel(tester, repository);
      repository.appointments.addError(StateError('boom'));
      await emit(tester, repository, handoffs: []);

      expect(byId(StaffPanelIds.appointmentsError), findsOneWidget);
      expect(find.text('Could not load the bookings.'), findsOneWidget);
      final retry = byId(StaffPanelIds.appointmentsRetry);
      expect(
        find.bySemanticsIdentifier(StaffPanelIds.appointmentsRetry),
        findsOneWidget,
      );
      expect(repository.appointmentWatches, 1);

      await tester.tap(retry);
      await tester.pump();
      expect(repository.appointmentWatches, 2);
      await emit(tester, repository, appointments: [booking()]);

      expect(byId(StaffPanelIds.appointmentsError), findsNothing);
      expect(byId(StaffPanelIds.appointmentCard('apt_0001')), findsOneWidget);
      handle.dispose();
    });

    testWidgets('exposes the automation ids to the semantics tree', (
      tester,
    ) async {
      final handle = tester.ensureSemantics();
      await pumpPanel(tester, repository);
      await emit(tester, repository, handoffs: [], appointments: []);

      for (final id in [
        StaffPanelIds.content,
        StaffPanelIds.handoffsEmpty,
        StaffPanelIds.appointmentsEmpty,
      ]) {
        expect(find.bySemanticsIdentifier(id), findsOneWidget, reason: id);
      }

      await emit(
        tester,
        repository,
        handoffs: [handoff()],
        appointments: [booking()],
      );
      for (final id in [
        StaffPanelIds.handoffList,
        StaffPanelIds.appointmentList,
        StaffPanelIds.handoffCard('ho_0001'),
        StaffPanelIds.appointmentCard('apt_0001'),
      ]) {
        expect(find.bySemanticsIdentifier(id), findsOneWidget, reason: id);
      }
      await tester.pump(highlight);
      handle.dispose();
    });
  });

  group('StaffPanel in the app', () {
    for (final size in const [
      Size(1280, 800),
      Size(900, 800),
      Size(400, 800),
    ]) {
      testWidgets('does not overflow at ${size.width.toInt()} px', (
        tester,
      ) async {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.reset);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [
              chatRepositoryOverride,
              staffRepositoryProvider.overrideWithValue(repository),
            ],
            child: const BarberHouseApp(),
          ),
        );
        await tester.pump();
        await emit(tester, repository, handoffs: [], appointments: []);
        expect(tester.takeException(), isNull);

        await emit(
          tester,
          repository,
          handoffs: [
            handoff(
              id: 'ho_0002',
              name: 'Maximilian Alexander Longname-Example',
              reason: HandoffReason.lateCancellation,
            ),
            handoff(),
          ],
          appointments: [
            booking(),
            booking(
              id: 'apt_0002',
              name: 'Maximilian Alexander Longname-Example',
              start: '2026-06-19T17:00:00-07:00',
            ),
          ],
        );
        expect(tester.takeException(), isNull);

        final panel = byId(StaffPanelIds.content);
        await tester.drag(panel, const Offset(0, -3000));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('message 3 books and message 4 hands off, live', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(1280, 1400);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      final backend = ScriptedBackend(
        now: DateTime.parse(AppConfig.defaultDemoNow),
        tokenDelay: Duration.zero,
        stepDelay: Duration.zero,
      );
      addTearDown(backend.dispose);
      final container = ProviderContainer(
        overrides: [
          ...appOverrides,
          scriptedBackendProvider.overrideWithValue(backend),
        ],
      );
      addTearDown(container.dispose);
      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: const BarberHouseApp(),
        ),
      );
      await tester.pumpAndSettle();
      expect(byId(StaffPanelIds.handoffsEmpty), findsOneWidget);
      expect(byId(StaffPanelIds.appointmentsEmpty), findsOneWidget);

      final chat = container.read(chatRepositoryProvider);
      Future<void> say(String message) async {
        await tester.runAsync(
          () => chat.send('demo-session', message).drain<void>(),
        );
        await tester.pumpAndSettle();
      }

      await say(
        'Hi! What time do you open on Saturday, and how much is a haircut?',
      );
      await say('Can I book a haircut for tomorrow afternoon?');
      await say('3 pm, please. My name is Alex Demo.');

      expect(byId(StaffPanelIds.appointmentCard('apt_0001')), findsOneWidget);
      expect(byId(StaffPanelIds.handoffsEmpty), findsOneWidget);

      await say('Last time was bad. I want a refund.');

      final card = byId(StaffPanelIds.handoffCard('ho_0001'));
      expect(card, findsOneWidget);
      expect(
        find.descendant(of: card, matching: find.text(AppStrings.en.newPill)),
        findsOneWidget,
      );
      expect(
        find.descendant(
          of: card,
          matching: find.text(
            'Customer Alex Demo requests a refund, citing a bad previous '
            'visit. Has a haircut booked for Fri Jun 19, 3:00 PM. Needs a '
            'staff decision on the refund.',
          ),
        ),
        findsOneWidget,
      );
      expect(
        find.descendant(
          of: card,
          matching: find.text('Booked: Haircut, Fri, Jun 19 · 3:00 PM'),
        ),
        findsOneWidget,
      );
      expect(byId(StaffPanelIds.appointmentCard('apt_0001')), findsOneWidget);
      await tester.pump(StaffPanel.defaultHighlight);
    });
  });
}
