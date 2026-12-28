import 'dart:async';

import 'package:barber_house_demo/app/app.dart';
import 'package:barber_house_demo/app/fake/scripted_backend.dart';
import 'package:barber_house_demo/app/providers.dart';
import 'package:barber_house_demo/core/automation/automation_ids.dart';
import 'package:barber_house_demo/core/config/app_config.dart';
import 'package:barber_house_demo/features/chat/chat_providers.dart';
import 'package:barber_house_demo/features/chat/domain/chat_event.dart';
import 'package:barber_house_demo/features/chat/domain/chat_repository.dart';
import 'package:barber_house_demo/features/chat/presentation/widgets/chat_notices.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

/// A [ChatRepository] whose replies the test pushes event by event.
final class ControlledChatRepository implements ChatRepository {
  final sent = <(String, String)>[];
  final _replies = <StreamController<ChatEvent>>[];

  /// The reply stream of the latest message.
  StreamController<ChatEvent> get reply => _replies.last;

  @override
  Stream<ChatEvent> send(String sessionId, String message) {
    sent.add((sessionId, message));
    final controller = StreamController<ChatEvent>();
    _replies.add(controller);
    return controller.stream;
  }
}

final input = find.byKey(const ValueKey(AutomationIds.chatInput));
final sendButton = find.byKey(const ValueKey(AutomationIds.chatSend));
final typing = find.byKey(const ValueKey(AutomationIds.chatTyping));
final errorNotice = find.byKey(const ValueKey(AutomationIds.chatError));
final retryButton = find.byKey(const ValueKey(AutomationIds.chatRetry));
Finder agent(int n) => find.byKey(ValueKey(AutomationIds.agentMessage(n)));
Finder customer(int n) =>
    find.byKey(ValueKey(AutomationIds.customerMessage(n)));

Future<void> pumpChat(
  WidgetTester tester, {
  ChatRepository? repository,
  Size size = const Size(1280, 800),
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final backend = ScriptedBackend(
    now: DateTime.parse(AppConfig.defaultDemoNow),
    tokenDelay: Duration.zero,
    stepDelay: Duration.zero,
  );
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        sessionIdProvider.overrideWithValue('test-session'),
        scriptedBackendProvider.overrideWithValue(backend),
        staffRepositoryOverride,
        if (repository != null)
          chatRepositoryProvider.overrideWithValue(repository)
        else
          chatRepositoryOverride,
      ],
      child: const BarberHouseApp(),
    ),
  );
  await tester.pumpAndSettle();
}

/// Types [text] in the field and presses Enter.
Future<void> typeAndEnter(WidgetTester tester, String text) async {
  await tester.enterText(input, text);
  await tester.testTextInput.receiveAction(TextInputAction.unspecified);
  await tester.pump();
}

String bubbleText(WidgetTester tester, Finder bubble) => tester
    .widgetList<Text>(find.descendant(of: bubble, matching: find.byType(Text)))
    .map((t) => t.textSpan?.toPlainText() ?? t.data ?? '')
    .join();

bool fieldEnabled(WidgetTester tester) =>
    tester.widget<TextField>(input).enabled ?? true;

bool sendEnabled(WidgetTester tester) =>
    tester.widget<IconButton>(sendButton).onPressed != null;

void main() {
  group('ChatScreen streaming', () {
    testWidgets('appends tokens to the agent bubble as they arrive', (
      tester,
    ) async {
      final repo = ControlledChatRepository();
      await pumpChat(tester, repository: repo);

      await typeAndEnter(tester, 'Hi! What time do you open on Saturday?');
      expect(repo.sent.single, (
        'test-session',
        'Hi! What time do you open on Saturday?',
      ));
      expect(customer(1), findsOneWidget);
      expect(tester.widget<TextField>(input).controller!.text, isEmpty);

      repo.reply.add(const TypingEvent());
      await tester.pump();
      expect(typing, findsOneWidget);
      expect(find.text('typing…'), findsOneWidget);
      expect(agent(1), findsNothing);

      repo.reply.add(const TokenEvent("On Saturdays we're open "));
      await tester.pump();
      expect(typing, findsNothing);
      expect(
        bubbleText(tester, agent(1)),
        startsWith("On Saturdays we're open"),
      );
      expect(bubbleText(tester, agent(1)), isNot(contains('9 AM')));

      repo.reply.add(const TokenEvent('from 9 AM to 3 PM.'));
      await tester.pump();
      expect(
        bubbleText(tester, agent(1)),
        startsWith("On Saturdays we're open from 9 AM to 3 PM."),
      );

      repo.reply.add(const DoneEvent());
      await tester.pumpAndSettle();
      expect(
        bubbleText(tester, agent(1)),
        "On Saturdays we're open from 9 AM to 3 PM.",
      );
      expect(agent(2), findsNothing);
    });

    testWidgets('says which tool runs while the agent works', (tester) async {
      final repo = ControlledChatRepository();
      await pumpChat(tester, repository: repo);
      await typeAndEnter(tester, 'Can I book a haircut for tomorrow?');

      repo.reply
        ..add(const TypingEvent())
        ..add(
          const ToolEvent(name: 'get_free_slots', status: ToolStatus.running),
        );
      await tester.pump();
      expect(find.text('Checking free times…'), findsOneWidget);

      repo.reply.add(
        const ToolEvent(name: 'get_free_slots', status: ToolStatus.ok),
      );
      await tester.pump();
      expect(find.text('typing…'), findsOneWidget);
    });
  });

  group('ChatScreen input', () {
    testWidgets(
      'keeps the field usable but blocks sending while a reply is in flight',
      (tester) async {
        final repo = ControlledChatRepository();
        await pumpChat(tester, repository: repo);

        expect(fieldEnabled(tester), isTrue);
        expect(sendEnabled(tester), isFalse, reason: 'nothing typed yet');
        await tester.enterText(input, 'Hello');
        await tester.pump();
        expect(sendEnabled(tester), isTrue);

        await tester.tap(sendButton);
        await tester.pump();
        // The field stays enabled (see ChatComposer): the customer can type
        // the next message, but neither the button nor Enter sends it.
        expect(fieldEnabled(tester), isTrue);
        expect(sendEnabled(tester), isFalse);
        await typeAndEnter(tester, 'Are you there?');
        expect(repo.sent, hasLength(1), reason: 'Enter is ignored while busy');
        expect(
          tester.widget<TextField>(input).controller!.text,
          'Are you there?',
          reason: 'the draft is kept',
        );

        repo.reply
          ..add(const TypingEvent())
          ..add(const TokenEvent('Hi there!'))
          ..add(const DoneEvent());
        await tester.pumpAndSettle();
        expect(sendEnabled(tester), isTrue);
        expect(tester.widget<TextField>(input).focusNode!.hasFocus, isTrue);
      },
    );

    testWidgets('submits on Enter without moving the focus away', (
      tester,
    ) async {
      final repo = ControlledChatRepository();
      await pumpChat(tester, repository: repo);

      // `send` makes EditableText restart its text input connection on
      // submit, which breaks the field on the web with semantics on.
      expect(
        tester.widget<TextField>(input).textInputAction,
        TextInputAction.unspecified,
      );
      await typeAndEnter(tester, 'Hello');
      expect(repo.sent, hasLength(1));
      expect(tester.widget<TextField>(input).focusNode!.hasFocus, isTrue);
    });

    testWidgets('ignores Enter on a blank message', (tester) async {
      final repo = ControlledChatRepository();
      await pumpChat(tester, repository: repo);

      await typeAndEnter(tester, '   ');
      expect(repo.sent, isEmpty);
      expect(customer(1), findsNothing);
    });
  });

  group('ChatScreen errors', () {
    testWidgets('shows an inline error and retries the same message', (
      tester,
    ) async {
      final repo = ControlledChatRepository();
      await pumpChat(tester, repository: repo);
      await typeAndEnter(tester, 'Can I book a haircut?');

      repo.reply
        ..add(const TypingEvent())
        ..add(const TokenEvent('Sure, '))
        ..add(const ErrorEvent(code: 'upstream_error', message: 'x'));
      await tester.pumpAndSettle();

      expect(errorNotice, findsOneWidget);
      expect(find.text(ChatErrorNotice.genericText), findsOneWidget);
      expect(agent(1), findsNothing, reason: 'the partial reply is dropped');
      expect(fieldEnabled(tester), isTrue, reason: 'the chat stays usable');

      await tester.tap(retryButton);
      await tester.pump();
      expect(repo.sent.map((s) => s.$2), [
        'Can I book a haircut?',
        'Can I book a haircut?',
      ]);
      expect(errorNotice, findsNothing);
      expect(customer(1), findsOneWidget);
      expect(customer(2), findsNothing, reason: 'no duplicate bubble');

      repo.reply
        ..add(const TypingEvent())
        ..add(const TokenEvent('Sure!'))
        ..add(const DoneEvent());
      await tester.pumpAndSettle();
      expect(bubbleText(tester, agent(1)), 'Sure!');
    });

    testWidgets('treats a broken stream as an error and keeps chatting', (
      tester,
    ) async {
      final repo = ControlledChatRepository();
      await pumpChat(tester, repository: repo);

      await typeAndEnter(tester, 'Hello');
      repo.reply.addError(StateError('network down'));
      await tester.pumpAndSettle();
      expect(errorNotice, findsOneWidget);

      await typeAndEnter(tester, 'Hello again');
      expect(errorNotice, findsOneWidget, reason: 'old error stays in history');
      unawaited(repo.reply.close());
      await tester.pumpAndSettle();
      expect(errorNotice, findsNWidgets(2), reason: 'ended without done');
      expect(customer(2), findsOneWidget);
      expect(
        retryButton,
        findsOneWidget,
        reason: 'only the trailing error can be sent again',
      );
      await tester.tap(retryButton);
      await tester.pump();
      expect(
        repo.sent.last.$2,
        'Hello again',
        reason: 'the button belongs to the newest error',
      );
    });

    testWidgets('a message too long for the server gets its own text', (
      tester,
    ) async {
      final repo = ControlledChatRepository();
      await pumpChat(tester, repository: repo);

      await typeAndEnter(tester, 'Hello');
      repo.reply.add(
        const ErrorEvent(code: 'message_too_long', message: 'Too long.'),
      );
      await tester.pumpAndSettle();

      expect(find.text(ChatErrorNotice.tooLongText), findsOneWidget);
      expect(find.text(ChatErrorNotice.genericText), findsNothing);
      expect(
        retryButton,
        findsNothing,
        reason: 'sending the same message again would fail the same way',
      );
      expect(fieldEnabled(tester), isTrue);
    });
  });

  group('ChatScreen section 3 flow (scripted backend)', () {
    for (final size in const [
      Size(1280, 800),
      Size(900, 800),
      Size(400, 900),
    ]) {
      testWidgets('runs the 6 messages at ${size.width.toInt()} px', (
        tester,
      ) async {
        await pumpChat(tester, size: size);

        await typeAndEnter(
          tester,
          'Hi! What time do you open on Saturday, and how much is a haircut?',
        );
        await tester.pumpAndSettle();
        expect(bubbleText(tester, agent(1)), contains('9 AM to 3 PM'));
        expect(bubbleText(tester, agent(1)), contains(r'$25'));

        await typeAndEnter(
          tester,
          'Can I book a haircut for tomorrow afternoon?',
        );
        await tester.pumpAndSettle();
        expect(bubbleText(tester, agent(2)), contains('2:30 PM or 3:00 PM'));

        await typeAndEnter(tester, '3 pm, please. My name is Alex Demo.');
        await tester.pumpAndSettle();
        final card = find.byKey(
          ValueKey(AutomationIds.appointmentCard('apt_0001')),
        );
        expect(card, findsOneWidget);
        for (final text in [
          'Booking confirmed',
          'Haircut',
          'Fri, Jun 19 · 3:00 PM',
          r'$25',
        ]) {
          expect(
            find.descendant(of: card, matching: find.text(text)),
            findsOneWidget,
            reason: text,
          );
        }
        expect(
          find.descendant(of: card, matching: find.text('Alex Demo')),
          findsOneWidget,
        );
        expect(
          find.descendant(of: card, matching: find.textContaining('apt_0001')),
          findsNothing,
        );
        expect(bubbleText(tester, agent(3)), contains("You're booked, Alex!"));

        await typeAndEnter(tester, 'Last time was bad. I want a refund.');
        await tester.pumpAndSettle();
        expect(
          find.byKey(ValueKey(AutomationIds.handoffNotice('ho_0001'))),
          findsOneWidget,
        );
        expect(bubbleText(tester, agent(4)), contains('Sam'));

        // Message 5 of the flow is the staff panel (F3), not a chat message.
        await typeAndEnter(tester, 'Thanks!');
        await tester.pumpAndSettle();
        expect(bubbleText(tester, agent(5)), contains('See you tomorrow'));

        expect(tester.takeException(), isNull, reason: 'no overflow');
        expect(
          find.byKey(const ValueKey(AutomationIds.demoBadge)),
          findsOneWidget,
        );
      });
    }
  });

  group('ChatScreen accessibility', () {
    testWidgets('exposes the controls and bubbles to the semantics tree', (
      tester,
    ) async {
      final handle = tester.ensureSemantics();
      final repo = ControlledChatRepository();
      await pumpChat(tester, repository: repo);

      expect(
        tester.getSemantics(
          find.bySemanticsIdentifier(AutomationIds.chatInput),
        ),
        isSemantics(isTextField: true, isEnabled: true),
      );
      await typeAndEnter(tester, 'Hello');
      repo.reply
        ..add(const TypingEvent())
        ..add(const TokenEvent('Hi!'))
        ..add(const DoneEvent());
      await tester.pumpAndSettle();

      expect(
        tester.getSemantics(
          find.bySemanticsIdentifier(AutomationIds.customerMessage(1)),
        ),
        matchesSemantics(label: 'You: Hello'),
      );
      expect(
        tester.getSemantics(
          find.bySemanticsIdentifier(AutomationIds.agentMessage(1)),
        ),
        matchesSemantics(label: 'Barber House: Hi!'),
      );
      expect(
        find.bySemanticsIdentifier(AutomationIds.chatSend),
        findsOneWidget,
      );
      handle.dispose();
    });
  });

  test('every tab gets a session id that matches the contract', () {
    final ids = {for (var i = 0; i < 50; i++) newTabSessionId()};
    expect(ids, hasLength(50));
    for (final id in ids) {
      expect(id, matches(RegExp(r'^[A-Za-z0-9_-]{1,64}$')));
    }
  });
}
