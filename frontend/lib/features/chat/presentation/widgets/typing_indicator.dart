import 'package:flutter/material.dart';

import '../../../../core/automation/automation_ids.dart';
import '../../../../core/theme/app_spacing.dart';
import '../../../../core/theme/chat_colors.dart';

/// The "typing..." bubble shown while the agent thinks or runs a tool.
///
/// While a tool runs, the label says what it does ("Checking free times...").
class TypingIndicator extends StatelessWidget {
  /// Creates the indicator for the tool [activeTool], if any.
  const TypingIndicator({this.activeTool, super.key});

  /// Name of the running tool (`get_free_slots`...), or `null`.
  final String? activeTool;

  /// The label shown for [tool].
  static String labelFor(String? tool) => switch (tool) {
    'get_free_slots' => 'Checking free times…',
    'book_appointment' => 'Booking your appointment…',
    'cancel_appointment' => 'Cancelling your appointment…',
    'handoff_to_human' => 'Contacting our team…',
    _ => 'typing…',
  };

  @override
  Widget build(BuildContext context) {
    final colors = ChatColors.of(context);
    final label = labelFor(activeTool);
    final style = Theme.of(context).textTheme.bodyLarge?.copyWith(
      fontSize: 16,
      fontStyle: FontStyle.italic,
      color: Theme.of(context).colorScheme.onSurfaceVariant,
    );
    return Align(
      alignment: Alignment.centerLeft,
      child: Semantics(
        identifier: AutomationIds.chatTyping,
        container: true,
        liveRegion: true,
        label: 'Barber House is $label',
        excludeSemantics: true,
        child: DecoratedBox(
          key: const ValueKey(AutomationIds.chatTyping),
          decoration: BoxDecoration(
            color: colors.agentBubble,
            border: Border.all(color: Theme.of(context).dividerColor),
            borderRadius: BorderRadius.circular(AppSpacing.radius),
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.lg,
              vertical: AppSpacing.md,
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const _Dots(),
                const SizedBox(width: AppSpacing.sm),
                Flexible(child: Text(label, style: style)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Three pulsing dots. Static when the platform asks for no animations.
class _Dots extends StatefulWidget {
  const _Dots();

  @override
  State<_Dots> createState() => _DotsState();
}

class _DotsState extends State<_Dots> with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1200),
  );

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (MediaQuery.disableAnimationsOf(context)) {
      _controller.value = 0.5;
      _controller.stop();
    } else if (!_controller.isAnimating) {
      _controller.repeat();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final color = Theme.of(context).colorScheme.onSurfaceVariant;
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) => Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          for (var i = 0; i < 3; i++)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 2),
              child: Opacity(
                opacity: _opacity(i),
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: color,
                    shape: BoxShape.circle,
                  ),
                  child: const SizedBox.square(dimension: 8),
                ),
              ),
            ),
        ],
      ),
    );
  }

  /// Each dot peaks a third of a cycle after the previous one.
  double _opacity(int index) {
    final phase = (_controller.value - index / 3) % 1.0;
    final wave = phase < 0.5 ? phase * 2 : (1 - phase) * 2;
    return 0.3 + 0.7 * wave;
  }
}
