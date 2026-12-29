import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/automation/automation_ids.dart';
import '../core/l10n/app_strings.dart';
import '../core/l10n/ui_language_provider.dart';
import '../core/theme/app_palette.dart';
import '../core/theme/app_spacing.dart';
import '../core/theme/chat_colors.dart';
import 'demo_badge.dart';
import 'language_picker.dart';

/// The app frame: header with the badge, chat on the left and the staff panel
/// on the right. Below [AppBreakpoints.split] the panel stacks under the chat.
///
/// [chat] and [staffPanel] are slots: F2 and F3 plug their screens in here.
class AppShell extends StatelessWidget {
  /// Creates the shell around the two areas.
  const AppShell({required this.chat, required this.staffPanel, super.key});

  /// Content of the customer chat area.
  final Widget chat;

  /// Content of the staff panel area.
  final Widget staffPanel;

  @override
  Widget build(BuildContext context) {
    final colors = ChatColors.of(context);
    final strings = AppStrings.of(context);
    final chatArea = _Area(
      id: AutomationIds.chatArea,
      label: strings.customerChatArea,
      color: colors.chatBackground,
      child: chat,
    );
    final panelArea = _Area(
      id: AutomationIds.staffPanel,
      label: strings.staffPanelArea,
      color: colors.panelBackground,
      child: staffPanel,
    );

    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            const _Header(),
            Expanded(
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final split = constraints.maxWidth >= AppBreakpoints.split;
                  return Flex(
                    direction: split ? Axis.horizontal : Axis.vertical,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Expanded(flex: 3, child: chatArea),
                      if (split)
                        const VerticalDivider(width: 1)
                      else
                        const Divider(height: 1),
                      Expanded(flex: 2, child: panelArea),
                    ],
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Header extends ConsumerWidget {
  const _Header();

  /// Below this width the badge moves under the title instead of beside it.
  static const _compactWidth = 560.0;

  /// The same, when the language picker sits in the header too.
  static const _compactWidthWithPicker = 1040.0;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final textTheme = Theme.of(context).textTheme;
    final showPicker = ref.watch(uiLanguageOptionsProvider).showPicker;
    final title = Row(
      children: [
        const ExcludeSemantics(
          child: CircleAvatar(
            radius: 18,
            backgroundColor: AppPalette.brass,
            child: Icon(Icons.content_cut, color: Colors.white, size: 18),
          ),
        ),
        const SizedBox(width: AppSpacing.md),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                'Barber House',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: textTheme.titleLarge?.copyWith(color: Colors.white),
              ),
              Text(
                AppStrings.of(context).chatSimulator,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: textTheme.bodySmall?.copyWith(color: Colors.white70),
              ),
            ],
          ),
        ),
      ],
    );

    return Semantics(
      identifier: AutomationIds.shellHeader,
      container: true,
      header: true,
      child: ColoredBox(
        key: const ValueKey(AutomationIds.shellHeader),
        color: AppPalette.slate,
        child: Padding(
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.lg,
            vertical: AppSpacing.md,
          ),
          child: LayoutBuilder(
            builder: (context, constraints) {
              final compactBelow = showPicker
                  ? _compactWidthWithPicker
                  : _compactWidth;
              if (constraints.maxWidth < compactBelow) {
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    title,
                    const SizedBox(height: AppSpacing.sm),
                    Wrap(
                      spacing: AppSpacing.md,
                      runSpacing: AppSpacing.sm,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        const DemoBadge(),
                        if (showPicker) const LanguagePicker(),
                      ],
                    ),
                  ],
                );
              }
              return Row(
                children: [
                  Expanded(child: title),
                  if (showPicker) ...[
                    const SizedBox(width: AppSpacing.sm),
                    const LanguagePicker(),
                    const SizedBox(width: AppSpacing.md),
                  ] else
                    const SizedBox(width: AppSpacing.sm),
                  const DemoBadge(),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}

class _Area extends StatelessWidget {
  const _Area({
    required this.id,
    required this.label,
    required this.color,
    required this.child,
  });

  final String id;
  final String label;
  final Color color;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      identifier: id,
      label: label,
      container: true,
      explicitChildNodes: true,
      child: ColoredBox(key: ValueKey(id), color: color, child: child),
    );
  }
}
