import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../../../core/automation/automation_ids.dart';
import '../../../../core/l10n/app_strings.dart';
import '../../../../core/theme/app_spacing.dart';
import '../chat_controller.dart';

/// The message field and the send button. Enter sends.
///
/// While [busy] the send button is disabled and Enter does nothing; the
/// field itself stays enabled, so the customer can type the next message.
///
/// The field is never disabled, and its configuration (hint included) never
/// changes during a turn, on purpose: on Flutter Web with semantics on
/// (`main.dart`) reconfiguring a focused field throws a null check in
/// `SemanticsTextEditingStrategy.applyConfiguration` and can leave the field
/// unable to take text. The hint only changes with the interface language,
/// and picking a language moves the focus to the picker first, so the field
/// is never focused when it is reconfigured (checked in the browser, #45).
class ChatComposer extends StatelessWidget {
  /// Creates the composer around [controller] and [focusNode].
  const ChatComposer({
    required this.controller,
    required this.focusNode,
    required this.busy,
    required this.onSend,
    super.key,
  });

  final TextEditingController controller;
  final FocusNode focusNode;

  /// Whether a reply is in flight.
  final bool busy;

  /// Called with the field text when the customer sends it.
  final ValueChanged<String> onSend;

  void _submit() {
    if (!busy && controller.text.trim().isNotEmpty) {
      onSend(controller.text);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final strings = AppStrings.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.lg,
        AppSpacing.sm,
        AppSpacing.lg,
        AppSpacing.lg,
      ),
      child: Row(
        children: [
          Expanded(
            child: Semantics(
              identifier: AutomationIds.chatInput,
              child: TextField(
                key: const ValueKey(AutomationIds.chatInput),
                controller: controller,
                focusNode: focusNode,
                autofocus: true,
                // Not `send`: on submit, `send` (like `done`) makes
                // EditableText restart its text input connection, and on the
                // web with semantics on the new connection never reattaches
                // to the field's DOM input, so the next message cannot be
                // typed. `unspecified` submits on Enter and keeps the field
                // focused, with no restart.
                textInputAction: TextInputAction.unspecified,
                onSubmitted: (_) => _submit(),
                maxLength: ChatController.maxMessageLength,
                maxLengthEnforcement: MaxLengthEnforcement.enforced,
                style: theme.textTheme.bodyLarge?.copyWith(fontSize: 18),
                decoration: InputDecoration(
                  hintText: strings.inputHint,
                  counterText: '',
                  contentPadding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.xl,
                    vertical: AppSpacing.lg,
                  ),
                ),
              ),
            ),
          ),
          const SizedBox(width: AppSpacing.sm),
          ValueListenableBuilder<TextEditingValue>(
            valueListenable: controller,
            builder: (context, value, _) {
              final canSend = !busy && value.text.trim().isNotEmpty;
              return Semantics(
                identifier: AutomationIds.chatSend,
                child: IconButton.filled(
                  key: const ValueKey(AutomationIds.chatSend),
                  onPressed: canSend ? _submit : null,
                  tooltip: strings.send,
                  iconSize: 26,
                  padding: const EdgeInsets.all(AppSpacing.md + 2),
                  icon: const Icon(Icons.send),
                ),
              );
            },
          ),
        ],
      ),
    );
  }
}
