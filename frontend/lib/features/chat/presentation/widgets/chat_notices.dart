import 'package:flutter/material.dart';

import '../../../../core/automation/automation_ids.dart';
import '../../../../core/domain/handoff_card.dart';
import '../../../../core/network/api_failure.dart';
import '../../../../core/theme/app_palette.dart';
import '../../../../core/theme/app_spacing.dart';

/// Centered note that the conversation was passed to a person.
///
/// The summary itself is for the staff panel; the customer only sees that a
/// person will follow up and why.
class HandoffNotice extends StatelessWidget {
  /// Creates the notice for [card].
  const HandoffNotice({required this.card, super.key});

  final HandoffCard card;

  /// Short customer-facing label of [reason].
  static String reasonLabel(HandoffReason reason) => switch (reason) {
    HandoffReason.refund => 'Refund request',
    HandoffReason.complaint => 'Complaint',
    HandoffReason.lateCancellation => 'Late cancellation',
    HandoffReason.outOfScope => 'Question for our team',
  };

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final id = AutomationIds.handoffNotice(card.handoffId);
    final text = 'Passed to our team · ${reasonLabel(card.reason)}';
    return Center(
      child: Semantics(
        identifier: id,
        container: true,
        label: text,
        excludeSemantics: true,
        child: DecoratedBox(
          key: ValueKey(id),
          decoration: BoxDecoration(
            color: AppPalette.badgeBackground,
            borderRadius: BorderRadius.circular(999),
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.lg,
              vertical: AppSpacing.sm,
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(
                  Icons.support_agent,
                  size: 20,
                  color: AppPalette.badgeText,
                ),
                const SizedBox(width: AppSpacing.sm),
                Flexible(
                  child: Text(
                    text,
                    textAlign: TextAlign.center,
                    style: theme.textTheme.labelLarge?.copyWith(
                      fontSize: 15,
                      color: AppPalette.badgeText,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Inline error under the failed message, with a "Try again" button when
/// sending it again can help.
class ChatErrorNotice extends StatelessWidget {
  /// Creates the notice; [onRetry] sends the failed message again, and a
  /// `null` [onRetry] hides the button.
  const ChatErrorNotice({
    required this.onRetry,
    this.text = ChatErrorNotice.genericText,
    super.key,
  });

  /// The text of most failures (also asserted by tests and the QA).
  static const genericText = 'Something went wrong, try again.';

  /// The text of a message the server rejected as too long (HTTP 413).
  static const tooLongText =
      'Your message is too long. Please keep it under 2000 characters.';

  /// The text shown for a failure with error [code] (one of `ApiErrorCode`).
  static String textFor(String? code) =>
      code == ApiErrorCode.messageTooLong ? tooLongText : genericText;

  /// The message shown.
  final String text;

  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Align(
      alignment: Alignment.centerLeft,
      child: DecoratedBox(
        key: const ValueKey(AutomationIds.chatError),
        decoration: BoxDecoration(
          color: theme.colorScheme.errorContainer,
          borderRadius: BorderRadius.circular(AppSpacing.radius),
        ),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(
            AppSpacing.lg,
            AppSpacing.xs,
            AppSpacing.xs,
            AppSpacing.xs,
          ),
          child: Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: AppSpacing.sm,
            children: [
              Semantics(
                identifier: AutomationIds.chatError,
                container: true,
                liveRegion: true,
                label: text,
                excludeSemantics: true,
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(
                      Icons.error_outline,
                      size: 20,
                      color: AppPalette.error,
                    ),
                    const SizedBox(width: AppSpacing.sm),
                    Flexible(
                      child: Text(
                        text,
                        style: theme.textTheme.bodyLarge?.copyWith(
                          color: theme.colorScheme.onErrorContainer,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              if (onRetry case final retry?)
                Semantics(
                  identifier: AutomationIds.chatRetry,
                  child: TextButton.icon(
                    key: const ValueKey(AutomationIds.chatRetry),
                    onPressed: retry,
                    icon: const Icon(Icons.refresh),
                    label: const Text('Try again'),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}
