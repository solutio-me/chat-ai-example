import 'package:flutter/material.dart';

import '../../../../core/l10n/app_strings.dart';
import '../../../../core/theme/app_spacing.dart';
import '../../../../core/theme/chat_colors.dart';
import 'inline_markdown.dart';

/// Who wrote a [MessageBubble].
enum BubbleAuthor { customer, agent }

/// One chat message: customer bubbles sit on the right, agent bubbles on the
/// left. The semantics label is the message text, so the QA can read it
/// through [automationId]. Agent text renders its `**bold**` runs
/// ([InlineMarkdown]); customer text is shown as typed.
class MessageBubble extends StatelessWidget {
  /// Creates a bubble.
  const MessageBubble({
    required this.author,
    required this.text,
    required this.automationId,
    required this.maxWidth,
    this.streaming = false,
    super.key,
  });

  final BubbleAuthor author;
  final String text;

  /// Semantics identifier and value key of the bubble.
  final String automationId;

  /// Widest the bubble may grow.
  final double maxWidth;

  /// Whether the text is still arriving (adds a soft cursor).
  final bool streaming;

  /// Style of the message text: large, for the video.
  static TextStyle? textStyle(BuildContext context) =>
      Theme.of(context).textTheme.bodyLarge?.copyWith(fontSize: 18);

  @override
  Widget build(BuildContext context) {
    final colors = ChatColors.of(context);
    final isCustomer = author == BubbleAuthor.customer;
    final shown = isCustomer ? text : InlineMarkdown.plain(text);
    final background = isCustomer ? colors.customerBubble : colors.agentBubble;
    final foreground = isCustomer
        ? colors.onCustomerBubble
        : colors.onAgentBubble;
    const radius = Radius.circular(AppSpacing.radius);
    const tail = Radius.circular(AppSpacing.xs);

    return Align(
      alignment: isCustomer ? Alignment.centerRight : Alignment.centerLeft,
      child: Semantics(
        identifier: automationId,
        container: true,
        label:
            '${isCustomer ? AppStrings.of(context).you : 'Barber House'}: '
            '$shown',
        excludeSemantics: true,
        child: ConstrainedBox(
          key: ValueKey(automationId),
          constraints: BoxConstraints(maxWidth: maxWidth),
          child: DecoratedBox(
            decoration: BoxDecoration(
              color: background,
              border: isCustomer
                  ? null
                  : Border.all(color: Theme.of(context).dividerColor),
              borderRadius: BorderRadius.only(
                topLeft: radius,
                topRight: radius,
                bottomLeft: isCustomer ? radius : tail,
                bottomRight: isCustomer ? tail : radius,
              ),
            ),
            child: Padding(
              padding: const EdgeInsets.symmetric(
                horizontal: AppSpacing.lg,
                vertical: AppSpacing.md,
              ),
              child: Text.rich(
                TextSpan(
                  text: isCustomer ? text : null,
                  children: [
                    if (!isCustomer)
                      ...InlineMarkdown.spans(
                        text,
                        bold: const TextStyle(fontWeight: FontWeight.w700),
                      ),
                    if (streaming)
                      TextSpan(
                        text: ' |',
                        style: TextStyle(
                          color: foreground.withValues(alpha: 0.35),
                        ),
                      ),
                  ],
                ),
                style: textStyle(context)?.copyWith(color: foreground),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
