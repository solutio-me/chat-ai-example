import 'package:flutter/material.dart';

import '../core/theme/app_theme.dart';
import '../features/chat/presentation/chat_placeholder.dart';
import '../features/staff_panel/presentation/staff_panel_placeholder.dart';
import 'shell.dart';

/// Root widget of the demo. Wrap it in a `ProviderScope`.
class BarberHouseApp extends StatelessWidget {
  /// Creates the app.
  const BarberHouseApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Barber House · demo with fictional data',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light(),
      home: const AppShell(
        chat: ChatPlaceholder(),
        staffPanel: StaffPanelPlaceholder(),
      ),
    );
  }
}
