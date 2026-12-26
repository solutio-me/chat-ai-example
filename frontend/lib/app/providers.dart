import 'dart:math';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/config/app_config.dart';
import '../core/network/api_client.dart';
import '../core/network/api_endpoint.dart';
import '../core/network/http_client_factory.dart';
import '../core/time/business_time.dart';
import '../features/chat/data/http_chat_repository.dart';
import '../features/chat/domain/chat_repository.dart';
import '../features/staff_panel/data/http_staff_repository.dart';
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

/// The HTTP client of the real API (`BACKEND=http`): same origin as the page
/// unless `--dart-define=API_BASE_URL` says otherwise.
final apiClientProvider = Provider<ApiClient>((ref) {
  final config = ref.watch(appConfigProvider);
  final client = ApiClient(
    endpoint: ApiEndpoint.fromBaseUrl(config.apiBaseUrl),
    httpClient: createApiHttpClient(),
  );
  ref.onDispose(client.close);
  return client;
});

/// The chat session of this browser tab.
///
/// Each tab (each page load) runs its own app and gets a fresh id, so two
/// tabs never share a conversation on the server. Override it in tests.
final sessionIdProvider = Provider<String>((ref) => newTabSessionId());

/// A random `session_id` that matches the contract pattern
/// `^[A-Za-z0-9_-]{1,64}$` (`docs/api-contract.md` §1.2), such as
/// `tab-k3v9x0q2m1ab`.
String newTabSessionId([Random? random]) {
  const alphabet = 'abcdefghijklmnopqrstuvwxyz0123456789';
  final source = random ?? Random.secure();
  final suffix = List.generate(
    12,
    (_) => alphabet[source.nextInt(alphabet.length)],
  ).join();
  return 'tab-$suffix';
}

/// Where customer messages go.
final chatRepositoryProvider = Provider<ChatRepository>((ref) {
  return switch (ref.watch(appConfigProvider).backendMode) {
    BackendMode.scripted => ScriptedChatRepository(
      ref.watch(scriptedBackendProvider),
    ),
    BackendMode.http => _httpChat(ref),
  };
});

ChatRepository _httpChat(Ref ref) {
  final repository = HttpChatRepository(ref.watch(apiClientProvider));
  ref.onDispose(repository.dispose);
  return repository;
}

/// Where the staff panel reads handoffs and bookings.
final staffRepositoryProvider = Provider<StaffRepository>((ref) {
  return switch (ref.watch(appConfigProvider).backendMode) {
    BackendMode.scripted => ScriptedStaffRepository(
      ref.watch(scriptedBackendProvider),
    ),
    BackendMode.http => _httpStaff(ref),
  };
});

StaffRepository _httpStaff(Ref ref) {
  final repository = HttpStaffRepository(ref.watch(apiClientProvider));
  ref.onDispose(repository.dispose);
  return repository;
}
