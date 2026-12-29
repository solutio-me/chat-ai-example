import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/automation/automation_ids.dart';
import '../../../core/l10n/app_strings.dart';
import '../../../core/network/api_failure.dart';
import '../../../core/theme/app_spacing.dart';
import 'chat_controller.dart';
import 'chat_state.dart';
import 'widgets/appointment_confirmation_card.dart';
import 'widgets/chat_composer.dart';
import 'widgets/chat_notices.dart';
import 'widgets/message_bubble.dart';
import 'widgets/typing_indicator.dart';

/// The customer chat: messages, "typing..." indicator, streamed replies,
/// booking cards, inline errors and the message field.
///
/// Built for the recording: large text, a limited column width and the
/// newest message pinned to the bottom (the list is reversed, so streamed
/// text never pushes the conversation out of view).
class ChatScreen extends ConsumerStatefulWidget {
  /// Creates the chat screen.
  const ChatScreen({super.key});

  /// Widest the conversation column gets on a large window.
  static const maxColumnWidth = 760.0;

  @override
  ConsumerState<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends ConsumerState<ChatScreen> {
  final _input = TextEditingController();
  final _focus = FocusNode();
  final _scroll = ScrollController();

  @override
  void dispose() {
    _input.dispose();
    _focus.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _send(String text) {
    ref.read(chatControllerProvider.notifier).send(text);
    _input.clear();
    _scrollToLatest();
  }

  void _retry() {
    ref.read(chatControllerProvider.notifier).retry();
    _scrollToLatest();
  }

  /// Offset 0 is the newest message in the reversed list.
  void _scrollToLatest() {
    if (_scroll.hasClients && _scroll.offset > 0) {
      _scroll.animateTo(
        0,
        duration: const Duration(milliseconds: 250),
        curve: Curves.easeOut,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    ref.listen(chatControllerProvider.select((s) => s.isBusy), (was, busy) {
      if (was == true && !busy) {
        // Bring the focus back to the field when the reply ends, in case
        // it moved (a click on the staff panel, the "Try again" button).
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) {
            _focus.requestFocus();
          }
        });
      }
    });
    final state = ref.watch(chatControllerProvider);

    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: ChatScreen.maxColumnWidth),
        child: Column(
          children: [
            Expanded(
              child: state.entries.isEmpty && !state.isBusy
                  ? const _EmptyChat()
                  : _MessageList(
                      state: state,
                      controller: _scroll,
                      onRetry: _retry,
                    ),
            ),
            ChatComposer(
              controller: _input,
              focusNode: _focus,
              busy: state.isBusy,
              onSend: _send,
            ),
          ],
        ),
      ),
    );
  }
}

class _MessageList extends StatelessWidget {
  const _MessageList({
    required this.state,
    required this.controller,
    required this.onRetry,
  });

  final ChatState state;
  final ScrollController controller;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final entries = state.entries;
    final typing = state.showsTyping;
    final count = entries.length + (typing ? 1 : 0);

    return LayoutBuilder(
      builder: (context, constraints) {
        final contentWidth = constraints.maxWidth - 2 * AppSpacing.lg;
        final bubbleWidth = math.min(contentWidth * 0.82, 560.0);
        final cardWidth = math.min(contentWidth, 380.0);

        return Semantics(
          identifier: AutomationIds.chatMessages,
          container: true,
          explicitChildNodes: true,
          child: ListView.builder(
            key: const ValueKey(AutomationIds.chatMessages),
            controller: controller,
            reverse: true,
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.lg,
              vertical: AppSpacing.lg,
            ),
            itemCount: count,
            itemBuilder: (context, index) {
              if (typing && index == 0) {
                return _Spaced(
                  child: TypingIndicator(activeTool: state.activeTool),
                );
              }
              final entry =
                  entries[entries.length - 1 - (index - (typing ? 1 : 0))];
              return _Spaced(
                key: ValueKey('entry-${entry.id}'),
                child: switch (entry) {
                  CustomerEntry(:final ordinal, :final text) => MessageBubble(
                    author: BubbleAuthor.customer,
                    text: text,
                    automationId: AutomationIds.customerMessage(ordinal),
                    maxWidth: bubbleWidth,
                  ),
                  AgentEntry(:final ordinal, :final text, :final streaming) =>
                    MessageBubble(
                      author: BubbleAuthor.agent,
                      text: text,
                      automationId: AutomationIds.agentMessage(ordinal),
                      maxWidth: bubbleWidth,
                      streaming: streaming,
                    ),
                  AppointmentEntry(:final card) => AppointmentConfirmationCard(
                    card: card,
                    maxWidth: cardWidth,
                  ),
                  HandoffEntry(:final card) => HandoffNotice(card: card),
                  ErrorEntry(:final code) => ChatErrorNotice(
                    text: ChatErrorNotice.textFor(AppStrings.of(context), code),
                    // Only the trailing error can be sent again (see
                    // ChatController.retry), and a message the server found
                    // too long would fail the same way.
                    onRetry:
                        identical(entry, entries.last) &&
                            code != ApiErrorCode.messageTooLong
                        ? onRetry
                        : null,
                  ),
                },
              );
            },
          ),
        );
      },
    );
  }
}

class _Spaced extends StatelessWidget {
  const _Spaced({required this.child, super.key});

  final Widget child;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs + 2),
    child: child,
  );
}

class _EmptyChat extends StatelessWidget {
  const _EmptyChat();

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final strings = AppStrings.of(context);
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(AppSpacing.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.forum_outlined,
              size: 44,
              color: theme.colorScheme.onSurfaceVariant,
            ),
            const SizedBox(height: AppSpacing.md),
            Text(
              strings.emptyChatTitle,
              textAlign: TextAlign.center,
              style: theme.textTheme.titleLarge,
            ),
            const SizedBox(height: AppSpacing.xs),
            Text(
              strings.emptyChatBody,
              textAlign: TextAlign.center,
              style: theme.textTheme.bodyLarge?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
