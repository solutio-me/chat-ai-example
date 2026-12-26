import 'package:barber_house_demo/app/app.dart';
import 'package:barber_house_demo/app/demo_badge.dart';
import 'package:barber_house_demo/app/providers.dart';
import 'package:barber_house_demo/core/automation/automation_ids.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

Future<void> pumpApp(WidgetTester tester, Size size) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    ProviderScope(overrides: appOverrides, child: const BarberHouseApp()),
  );
  await tester.pumpAndSettle();
}

void main() {
  final chat = find.byKey(const ValueKey(AutomationIds.chatArea));
  final panel = find.byKey(const ValueKey(AutomationIds.staffPanel));
  final badge = find.byKey(const ValueKey(AutomationIds.demoBadge));

  group('AppShell', () {
    testWidgets('shows the header and the demo badge', (tester) async {
      await pumpApp(tester, const Size(1280, 800));

      expect(find.text('Barber House'), findsOneWidget);
      expect(badge, findsOneWidget);
      expect(find.text(DemoBadge.text), findsOneWidget);
    });

    testWidgets('puts chat left of the panel on a wide window', (tester) async {
      await pumpApp(tester, const Size(1280, 800));

      expect(chat, findsOneWidget);
      expect(panel, findsOneWidget);
      final chatRect = tester.getRect(chat);
      final panelRect = tester.getRect(panel);
      expect(chatRect.right, lessThanOrEqualTo(panelRect.left));
      expect(chatRect.top, panelRect.top);
      expect(chatRect.width, greaterThan(panelRect.width));
    });

    testWidgets('stacks the panel under the chat on a narrow window', (
      tester,
    ) async {
      await pumpApp(tester, const Size(600, 900));

      final chatRect = tester.getRect(chat);
      final panelRect = tester.getRect(panel);
      expect(chatRect.bottom, lessThanOrEqualTo(panelRect.top));
      expect(chatRect.left, panelRect.left);
      expect(badge, findsOneWidget);
    });

    testWidgets('keeps the badge visible on a phone-sized window', (
      tester,
    ) async {
      await pumpApp(tester, const Size(360, 740));

      expect(tester.takeException(), isNull);
      final badgeRect = tester.getRect(badge);
      expect(badgeRect.right, lessThanOrEqualTo(360));
    });

    testWidgets('exposes the automation ids to the semantics tree', (
      tester,
    ) async {
      final handle = tester.ensureSemantics();
      await pumpApp(tester, const Size(1280, 800));

      for (final id in [
        AutomationIds.demoBadge,
        AutomationIds.chatArea,
        AutomationIds.staffPanel,
        AutomationIds.shellHeader,
      ]) {
        expect(find.bySemanticsIdentifier(id), findsOneWidget, reason: id);
      }
      expect(
        tester.getSemantics(
          find.bySemanticsIdentifier(AutomationIds.demoBadge),
        ),
        matchesSemantics(label: DemoBadge.text),
      );
      handle.dispose();
    });
  });
}
