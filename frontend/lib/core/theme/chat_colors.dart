import 'package:flutter/material.dart';

import 'app_palette.dart';

/// Colors specific to the conversation, read with
/// [ChatColors.of].
@immutable
final class ChatColors extends ThemeExtension<ChatColors> {
  /// Creates a set of chat colors.
  const ChatColors({
    required this.chatBackground,
    required this.customerBubble,
    required this.onCustomerBubble,
    required this.agentBubble,
    required this.onAgentBubble,
    required this.badgeBackground,
    required this.onBadge,
    required this.panelBackground,
  });

  /// The chat colors of the current theme.
  ///
  /// Fails with a clear message when the theme was not built by `AppTheme`
  /// (a widget test that pumps a bare `MaterialApp`, for example).
  static ChatColors of(BuildContext context) {
    final colors = Theme.of(context).extension<ChatColors>();
    assert(
      colors != null,
      'ChatColors missing from the theme: use AppTheme.light().',
    );
    return colors!;
  }

  /// The light set used by the demo.
  static const light = ChatColors(
    chatBackground: AppPalette.paper,
    customerBubble: AppPalette.slate,
    onCustomerBubble: Colors.white,
    agentBubble: AppPalette.surface,
    onAgentBubble: AppPalette.ink,
    badgeBackground: AppPalette.badgeBackground,
    onBadge: AppPalette.badgeText,
    panelBackground: Color(0xFFFBFAF7),
  );

  final Color chatBackground;
  final Color customerBubble;
  final Color onCustomerBubble;
  final Color agentBubble;
  final Color onAgentBubble;
  final Color badgeBackground;
  final Color onBadge;
  final Color panelBackground;

  @override
  ChatColors copyWith({
    Color? chatBackground,
    Color? customerBubble,
    Color? onCustomerBubble,
    Color? agentBubble,
    Color? onAgentBubble,
    Color? badgeBackground,
    Color? onBadge,
    Color? panelBackground,
  }) {
    return ChatColors(
      chatBackground: chatBackground ?? this.chatBackground,
      customerBubble: customerBubble ?? this.customerBubble,
      onCustomerBubble: onCustomerBubble ?? this.onCustomerBubble,
      agentBubble: agentBubble ?? this.agentBubble,
      onAgentBubble: onAgentBubble ?? this.onAgentBubble,
      badgeBackground: badgeBackground ?? this.badgeBackground,
      onBadge: onBadge ?? this.onBadge,
      panelBackground: panelBackground ?? this.panelBackground,
    );
  }

  @override
  ChatColors lerp(ChatColors? other, double t) {
    if (other == null) {
      return this;
    }
    return ChatColors(
      chatBackground: Color.lerp(chatBackground, other.chatBackground, t)!,
      customerBubble: Color.lerp(customerBubble, other.customerBubble, t)!,
      onCustomerBubble: Color.lerp(
        onCustomerBubble,
        other.onCustomerBubble,
        t,
      )!,
      agentBubble: Color.lerp(agentBubble, other.agentBubble, t)!,
      onAgentBubble: Color.lerp(onAgentBubble, other.onAgentBubble, t)!,
      badgeBackground: Color.lerp(badgeBackground, other.badgeBackground, t)!,
      onBadge: Color.lerp(onBadge, other.onBadge, t)!,
      panelBackground: Color.lerp(panelBackground, other.panelBackground, t)!,
    );
  }
}
