import 'package:flutter/material.dart';

import '../../../core/theme/app_spacing.dart';

/// Temporary content of the chat area, replaced by the chat screen in F2.
class ChatPlaceholder extends StatelessWidget {
  /// Creates the placeholder.
  const ChatPlaceholder({super.key});

  @override
  Widget build(BuildContext context) {
    return const _Placeholder(
      icon: Icons.forum_outlined,
      title: 'Customer chat',
      body: 'The conversation with the agent appears here.',
    );
  }
}

class _Placeholder extends StatelessWidget {
  const _Placeholder({
    required this.icon,
    required this.title,
    required this.body,
  });

  final IconData icon;
  final String title;
  final String body;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 40, color: theme.colorScheme.onSurfaceVariant),
            const SizedBox(height: AppSpacing.md),
            Text(title, style: theme.textTheme.titleMedium),
            const SizedBox(height: AppSpacing.xs),
            Text(
              body,
              textAlign: TextAlign.center,
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
