import 'dart:math';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'domain/chat_repository.dart';

/// Where customer messages go.
///
/// The feature only declares this port: the app binds it to an adapter
/// (`chatRepositoryOverride` in `lib/app/providers.dart`), and tests override
/// it with a fake.
final chatRepositoryProvider = Provider<ChatRepository>(
  (ref) => throw UnimplementedError(
    'chatRepositoryProvider is not bound: add the app overrides '
    '(appOverrides) to the ProviderScope, or override it in the test.',
  ),
);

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
