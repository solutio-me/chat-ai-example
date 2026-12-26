import 'package:flutter/foundation.dart';

import '../time/business_time.dart';

/// Where the app gets its chat and staff-panel data from.
enum BackendMode {
  /// In-memory `ScriptedBackend` that replays the contract fixtures.
  scripted,

  /// The real FastAPI backend over HTTP and SSE (wired in F1).
  http,
}

/// Build-time configuration, read from `--dart-define` values.
///
/// ```sh
/// flutter run -d chrome --dart-define=BACKEND=http --dart-define=API_BASE_URL=http://localhost:8000
/// ```
@immutable
final class AppConfig {
  /// Creates a configuration with explicit values (tests, overrides).
  const AppConfig({
    required this.backendMode,
    required this.apiBaseUrl,
    required this.demoNow,
    this.businessTime = BusinessTime.phoenix,
  });

  /// Reads the configuration from the compile-time environment.
  ///
  /// Throws an [ArgumentError] naming the bad define when a value is invalid.
  factory AppConfig.fromEnvironment() {
    const backend = String.fromEnvironment('BACKEND', defaultValue: 'scripted');
    const apiBaseUrl = String.fromEnvironment('API_BASE_URL');
    const demoNow = String.fromEnvironment(
      'DEMO_NOW',
      defaultValue: defaultDemoNow,
    );

    final mode = BackendMode.values.asNameMap()[backend];
    if (mode == null) {
      throw ArgumentError.value(
        backend,
        'BACKEND',
        'Use one of: ${BackendMode.values.map((m) => m.name).join(', ')}',
      );
    }
    final now = DateTime.tryParse(demoNow);
    if (now == null || !now.isUtc) {
      throw ArgumentError.value(
        demoNow,
        'DEMO_NOW',
        'Use an ISO 8601 time with an offset, such as $defaultDemoNow',
      );
    }
    return AppConfig(backendMode: mode, apiBaseUrl: apiBaseUrl, demoNow: now);
  }

  /// The fixed clock of the contract fixtures (`NOW` in
  /// `contracts/fixtures/README.md`): Thursday, so "tomorrow" is Friday
  /// 2026-06-19.
  static const defaultDemoNow = '2026-06-18T13:00:00-07:00';

  /// Which data source the repositories use.
  final BackendMode backendMode;

  /// Base URL of the API. Empty means same origin (FastAPI serves the app).
  final String apiBaseUrl;

  /// The fixed "now" every relative date of the demo is computed from.
  final DateTime demoNow;

  /// Wall clock of the business (`BUSINESS_TZ`, America/Phoenix).
  final BusinessTime businessTime;
}
