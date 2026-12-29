import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/l10n/app_strings.dart';
import '../core/l10n/ui_language_provider.dart';
import '../core/theme/app_theme.dart';
import '../features/chat/presentation/chat_screen.dart';
import '../features/staff_panel/presentation/staff_panel.dart';
import 'shell.dart';

/// Root widget of the demo. Wrap it in a `ProviderScope`.
class BarberHouseApp extends ConsumerWidget {
  /// Creates the app.
  const BarberHouseApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final strings = AppStrings.forLanguage(ref.watch(uiLanguageProvider));
    return MaterialApp(
      title: 'Barber House · demo with fictional data',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light(),
      // Only the scope changes with the language: the screens below keep
      // their state (the conversation, the panel lists, the typed text).
      builder: (context, child) =>
          AppStringsScope(strings: strings, child: child!),
      home: const AppShell(chat: ChatScreen(), staffPanel: StaffPanel()),
    );
  }
}
