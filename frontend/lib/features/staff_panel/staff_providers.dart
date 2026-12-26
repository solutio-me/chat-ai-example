import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'domain/staff_repository.dart';

/// Where the staff panel reads handoffs and bookings.
///
/// The feature only declares this port: the app binds it to an adapter
/// (`staffRepositoryOverride` in `lib/app/providers.dart`), and tests
/// override it with a fake.
final staffRepositoryProvider = Provider<StaffRepository>(
  (ref) => throw UnimplementedError(
    'staffRepositoryProvider is not bound: add the app overrides '
    '(appOverrides) to the ProviderScope, or override it in the test.',
  ),
);
