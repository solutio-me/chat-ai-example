import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/config/app_config.dart';
import '../core/time/business_time.dart';
import '../features/chat/domain/chat_repository.dart';
import '../features/staff_panel/domain/staff_repository.dart';
import 'fake/scripted_backend.dart';
import 'fake/scripted_repositories.dart';

/// Build-time configuration. Override it in tests.
final appConfigProvider = Provider<AppConfig>(
  (ref) => AppConfig.fromEnvironment(),
);

/// The in-memory backend shared by the chat and the staff panel, so a booking
/// made in the chat shows up in the panel.
final scriptedBackendProvider = Provider<ScriptedBackend>((ref) {
  final config = ref.watch(appConfigProvider);
  final backend = ScriptedBackend(
    now: config.demoNow,
    businessTime: config.businessTime,
  );
  ref.onDispose(backend.dispose);
  return backend;
});

/// Wall clock of the business: format card times with
/// `DemoFormat.time(ref.watch(businessTimeProvider).wall(card.startAt))`.
final businessTimeProvider = Provider<BusinessTime>(
  (ref) => ref.watch(appConfigProvider).businessTime,
);

/// The chat session of this browser tab (`session_id` of the fixtures).
final sessionIdProvider = Provider<String>((ref) => 'demo-session');

/// Where customer messages go.
final chatRepositoryProvider = Provider<ChatRepository>((ref) {
  return switch (ref.watch(appConfigProvider).backendMode) {
    BackendMode.scripted => ScriptedChatRepository(
      ref.watch(scriptedBackendProvider),
    ),
    // F1 (#23) adds the SSE client and returns it here.
    BackendMode.http => throw UnimplementedError(
      'BACKEND=http needs the HTTP client from ticket F1.',
    ),
  };
});

/// Where the staff panel reads handoffs and bookings.
final staffRepositoryProvider = Provider<StaffRepository>((ref) {
  return switch (ref.watch(appConfigProvider).backendMode) {
    BackendMode.scripted => ScriptedStaffRepository(
      ref.watch(scriptedBackendProvider),
    ),
    // F1 (#23) adds the REST client and returns it here.
    BackendMode.http => throw UnimplementedError(
      'BACKEND=http needs the HTTP client from ticket F1.',
    ),
  };
});
