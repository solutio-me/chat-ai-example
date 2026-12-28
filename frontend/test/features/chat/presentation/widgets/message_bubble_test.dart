import 'package:barber_house_demo/core/theme/app_theme.dart';
import 'package:barber_house_demo/features/chat/presentation/widgets/inline_markdown.dart';
import 'package:barber_house_demo/features/chat/presentation/widgets/message_bubble.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const bold = TextStyle(fontWeight: FontWeight.w700);

List<(String, bool)> runs(String text) => [
  for (final span in InlineMarkdown.spans(text, bold: bold))
    (span.text!, span.style == bold),
];

Future<void> pumpBubble(
  WidgetTester tester,
  String text, {
  BubbleAuthor author = BubbleAuthor.agent,
  bool streaming = false,
}) => tester.pumpWidget(
  MaterialApp(
    theme: AppTheme.light(),
    home: Scaffold(
      body: MessageBubble(
        author: author,
        text: text,
        automationId: 'bubble',
        maxWidth: 400,
        streaming: streaming,
      ),
    ),
  ),
);

String rendered(WidgetTester tester) => tester
    .widget<RichText>(
      find.descendant(
        of: find.byKey(const ValueKey('bubble')),
        matching: find.byType(RichText),
      ),
    )
    .text
    .toPlainText();

void main() {
  group('InlineMarkdown', () {
    test('turns **runs** bold and drops the markers', () {
      expect(runs('Opens at **9:00 AM** on Saturday.'), [
        ('Opens at ', false),
        ('9:00 AM', true),
        (' on Saturday.', false),
      ]);
    });

    test('leaves text without markers alone', () {
      expect(runs('A haircut is \$25.'), [('A haircut is \$25.', false)]);
    });

    test('hides a marker still waiting for its pair mid-stream', () {
      expect(runs('A **haircut is'), [('A ', false), ('haircut is', true)]);
      expect(runs('A haircut **'), [('A haircut ', false)]);
    });

    test('plain text drops every marker', () {
      expect(InlineMarkdown.plain('**Hi** there **'), 'Hi there ');
    });
  });

  group('MessageBubble', () {
    testWidgets('an agent bubble shows no asterisks', (tester) async {
      await pumpBubble(tester, 'Closes at **3:00 PM**.');

      expect(rendered(tester), 'Closes at 3:00 PM.');
      expect(
        tester.getSemantics(find.byKey(const ValueKey('bubble'))),
        matchesSemantics(label: 'Barber House: Closes at 3:00 PM.'),
      );
    });

    testWidgets('keeps the soft cursor while streaming', (tester) async {
      await pumpBubble(tester, 'Closes at **3:', streaming: true);

      expect(rendered(tester), 'Closes at 3: |');
    });

    testWidgets('a customer bubble shows the text as typed', (tester) async {
      await pumpBubble(tester, 'I said **now**', author: BubbleAuthor.customer);

      expect(rendered(tester), 'I said **now**');
    });
  });
}
