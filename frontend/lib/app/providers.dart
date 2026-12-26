import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;

import '../core/config/app_config.dart';
import '../core/di/core_providers.dart';
import '../core/network/api_client.dart';
import '../core/network/api_endpoint.dart';
import '../core/network/http_client_factory.dart';
import '../features/chat/chat_providers.dart';
import '../features/chat/data/http_chat_repository.dart';
import '../features/chat/domain/chat_repository.dart';
import '../features/staff_panel/data/http_staff_repository.dart';
import '../features/staff_panel/domain/staff_repository.dart';
import '../features/staff_panel/staff_providers.dart';
import 'fake/scripted_backend.dart';
import 'fake/scripted_repositories.dart';

/// Composition root: binds the ports the features declare
/// ([chatRepositoryProvider], [staffRepositoryProvider]) to the adapters
/// chosen by [AppConfig.backendMode].
///
/// The features never import `app/`: they read their own providers, and this
/// list plugs the adapters in at the root `ProviderScope`.
final List<Override> appOverrides = [
  chatRepositoryOverride,
  staffRepositoryOverride,
];

/// The app binding of [chatRepositoryProvider]. Use it alone in a test that
/// fakes the staff repository but keeps the real chat wiring.
final Override chatRepositoryOverride = chatRepositoryProvider.overrideWith(
  (ref) => switch (ref.watch(appConfigProvider).backendMode) {
    BackendMode.scripted => ScriptedChatRepository(
      ref.watch(scriptedBackendProvider),
    ),
    BackendMode.http => _httpChat(ref),
  },
);

/// The app binding of [staffRepositoryProvider]. Use it alone in a test that
/// fakes the chat repository but keeps the real staff wiring.
final Override staffRepositoryOverride = staffRepositoryProvider.overrideWith(
  (ref) => switch (ref.watch(appConfigProvider).backendMode) {
    BackendMode.scripted => ScriptedStaffRepository(
      ref.watch(scriptedBackendProvider),
    ),
    BackendMode.http => _httpStaff(ref),
  },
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

ChatRepository _httpChat(Ref ref) {
  final repository = HttpChatRepository(ref.watch(apiClientProvider));
  ref.onDispose(repository.dispose);
  return repository;
}

StaffRepository _httpStaff(Ref ref) {
  final repository = HttpStaffRepository(ref.watch(apiClientProvider));
  ref.onDispose(repository.dispose);
  return repository;
}
