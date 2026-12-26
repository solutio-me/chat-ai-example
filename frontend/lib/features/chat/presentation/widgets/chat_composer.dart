import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../../../core/automation/automation_ids.dart';
import '../../../../core/theme/app_spacing.dart';
import '../chat_controller.dart';

/// The message field and the send button. Enter sends.
///
/// While [busy] the field and the button are disabled.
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
                enabled: !busy,
                autofocus: true,
                textInputAction: TextInputAction.send,
                onSubmitted: (_) => _submit(),
                // Keep the focus after Enter: the field comes back enabled
                // for the next message.
                onEditingComplete: () {},
                maxLength: ChatController.maxMessageLength,
                maxLengthEnforcement: MaxLengthEnforcement.enforced,
                style: theme.textTheme.bodyLarge?.copyWith(fontSize: 18),
                decoration: InputDecoration(
                  hintText: busy ? 'Waiting for the reply…' : 'Type a message',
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
                  tooltip: 'Send',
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
