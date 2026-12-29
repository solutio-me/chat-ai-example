import 'package:barber_house_demo/app/app.dart';
import 'package:barber_house_demo/app/fake/scripted_backend.dart';
import 'package:barber_house_demo/app/providers.dart';
import 'package:barber_house_demo/core/automation/automation_ids.dart';
import 'package:barber_house_demo/core/config/app_config.dart';
import 'package:barber_house_demo/core/domain/handoff_card.dart';
import 'package:barber_house_demo/core/l10n/app_strings.dart';
import 'package:barber_house_demo/core/l10n/ui_language.dart';
import 'package:barber_house_demo/core/l10n/ui_language_provider.dart';
import 'package:barber_house_demo/features/chat/chat_providers.dart';
import 'package:barber_house_demo/features/chat/presentation/chat_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

final picker = find.byKey(const ValueKey(AutomationIds.languagePicker));
final input = find.byKey(const ValueKey(AutomationIds.chatInput));
final bookingCard = find.byKey(
  ValueKey(AutomationIds.appointmentCard('apt_0001')),
);
Finder agent(int n) => find.byKey(ValueKey(AutomationIds.agentMessage(n)));
Finder customer(int n) =>
    find.byKey(ValueKey(AutomationIds.customerMessage(n)));

Future<void> pumpApp(
  WidgetTester tester, {
  UiLanguageOptions options = const UiLanguageOptions(),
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
        uiLanguageOptionsProvider.overrideWithValue(options),
        ...appOverrides,
      ],
      child: const BarberHouseApp(),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> send(WidgetTester tester, String text) async {
  await tester.enterText(input, text);
  await tester.testTextInput.receiveAction(TextInputAction.unspecified);
  await tester.pumpAndSettle();
}

Future<void> choose(WidgetTester tester, UiLanguage language) async {
  await tester.tap(find.byType(DropdownButton<UiLanguage>));
  await tester.pumpAndSettle();
  // The open menu shows each option once more, above the closed button.
  await tester.tap(
    find.byKey(ValueKey(AutomationIds.languageOption(language.tag))).last,
  );
  await tester.pumpAndSettle();
}

void main() {
  group('Language picker', () {
    testWidgets('shows the "Idioma da interface" label, English by default', (
      tester,
    ) async {
      await pumpApp(tester);

      expect(picker, findsOneWidget);
      expect(find.text('Idioma da interface'), findsOneWidget);
      expect(find.text('English'), findsOneWidget);
      // Today's English texts, unchanged.
      for (final text in [
        'Chat simulator',
        'Chat with Barber House',
        'Staff panel',
        'Handoffs',
        'Bookings',
        'demo with fictional data',
      ]) {
        expect(find.text(text), findsWidgets, reason: text);
      }
    });

    testWidgets('relabels the UI at once and keeps the conversation', (
      tester,
    ) async {
      await pumpApp(tester);

      await send(tester, 'Can I book a haircut for tomorrow afternoon?');
      await send(tester, '3 pm, please. My name is Alex Demo.');
      final agentReply = tester
          .getSemantics(agent(2))
          .label; // the agent's own words, not UI text
      expect(bookingCard, findsOneWidget);
      expect(
        find.descendant(of: bookingCard, matching: find.text('When')),
        findsOneWidget,
      );
      await tester.enterText(input, 'half-typed');
      final chat = ProviderScope.containerOf(tester.element(input));
      final entriesBefore = chat.read(chatControllerProvider).entries;

      await choose(tester, UiLanguage.ptBr);

      // Same conversation (the latest entries are on screen; the first
      // message scrolled up), same text field content.
      expect(chat.read(chatControllerProvider).entries, entriesBefore);
      expect(customer(2), findsOneWidget);
      expect(tester.getSemantics(agent(2)).label, agentReply);
      expect(tester.widget<TextField>(input).controller!.text, 'half-typed');
      // Interface text in Portuguese.
      expect(find.text('Simulador de chat'), findsOneWidget);
      expect(find.text('Painel da equipe'), findsOneWidget);
      expect(find.text('Agendamentos'), findsOneWidget);
      expect(
        find.descendant(of: bookingCard, matching: find.text('Quando')),
        findsOneWidget,
      );
      expect(
        find.descendant(
          of: bookingCard,
          matching: find.text('sex, 19 de jun · 15:00'),
        ),
        findsOneWidget,
      );
      expect(find.text('Idioma da interface'), findsOneWidget);
      expect(find.text('Português (Brasil)'), findsOneWidget);

      await choose(tester, UiLanguage.es);
      expect(find.text('Panel del equipo'), findsOneWidget);
      expect(
        find.descendant(of: bookingCard, matching: find.text('Cuándo')),
        findsOneWidget,
      );
      expect(customer(2), findsOneWidget);

      await choose(tester, UiLanguage.en);
      expect(find.text('Staff panel'), findsOneWidget);
      expect(
        find.descendant(
          of: bookingCard,
          matching: find.text('Fri, Jun 19 · 3:00 PM'),
        ),
        findsOneWidget,
      );
      expect(tester.takeException(), isNull);
    });

    testWidgets('?ui= picks the starting language', (tester) async {
      await pumpApp(
        tester,
        options: UiLanguageOptions.fromUri(Uri.parse('/?ui=es')),
      );

      expect(find.text('Chatea con Barber House'), findsOneWidget);
      expect(find.text('Español'), findsOneWidget);
    });

    testWidgets('?picker=off hides it and keeps English', (tester) async {
      await pumpApp(
        tester,
        options: UiLanguageOptions.fromUri(Uri.parse('/?picker=off')),
      );

      expect(picker, findsNothing);
      expect(find.text('Idioma da interface'), findsNothing);
      expect(find.text('Chat simulator'), findsOneWidget);
    });

    for (final size in const [
      Size(1280, 800),
      Size(900, 800),
      Size(360, 740),
    ]) {
      testWidgets('fits at ${size.width.toInt()} px in every language', (
        tester,
      ) async {
        for (final language in UiLanguage.values) {
          await pumpApp(
            tester,
            size: size,
            options: UiLanguageOptions(initial: language),
          );
          expect(tester.takeException(), isNull, reason: language.tag);
          expect(picker, findsOneWidget);
        }
      });
    }

    testWidgets('exposes the picker to the semantics tree', (tester) async {
      final handle = tester.ensureSemantics();
      await pumpApp(tester);

      expect(
        find.bySemanticsIdentifier(AutomationIds.languagePicker),
        findsOneWidget,
      );
      handle.dispose();
    });
  });

  group('UiLanguageOptions', () {
    test('reads ui and picker from the URL', () {
      final none = UiLanguageOptions.fromUri(Uri.parse('/'));
      expect(none.initial, UiLanguage.en);
      expect(none.showPicker, isTrue);

      final pt = UiLanguageOptions.fromUri(Uri.parse('/?ui=pt-BR&picker=off'));
      expect(pt.initial, UiLanguage.ptBr);
      expect(pt.showPicker, isFalse);

      expect(
        UiLanguageOptions.fromUri(Uri.parse('/?ui=klingon')).initial,
        UiLanguage.en,
      );
    });

    test('accepts the usual spellings of each tag', () {
      expect(UiLanguage.tryParse('pt'), UiLanguage.ptBr);
      expect(UiLanguage.tryParse('pt_BR'), UiLanguage.ptBr);
      expect(UiLanguage.tryParse('ES'), UiLanguage.es);
      expect(UiLanguage.tryParse(null), isNull);
    });
  });

  group('AppStrings', () {
    final friday3pm = DateTime.utc(2026, 6, 19, 15);

    test('English dates match DemoFormat', () {
      expect(AppStrings.en.dayAndTime(friday3pm), 'Fri, Jun 19 · 3:00 PM');
      expect(AppStrings.en.weekdayShort(friday3pm), 'FRI');
    });

    test('Portuguese and Spanish dates use a 24-hour clock', () {
      expect(AppStrings.ptBr.dayAndTime(friday3pm), 'sex, 19 de jun · 15:00');
      expect(AppStrings.es.dayAndTime(friday3pm), 'vie, 19 de jun · 15:00');
      expect(AppStrings.ptBr.weekdayShort(friday3pm), 'SEX');
    });

    test('every language names every handoff reason', () {
      for (final strings in [AppStrings.en, AppStrings.ptBr, AppStrings.es]) {
        for (final reason in HandoffReason.values) {
          expect(strings.reasonLabel(reason), isNotEmpty);
          expect(strings.passedToTeam(reason), isNotEmpty);
        }
      }
    });
  });
}
