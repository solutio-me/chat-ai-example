import 'package:flutter/foundation.dart';

/// Where the API lives, and how to build the URL of each route.
///
/// In the recording the app is served by FastAPI itself, so the API is on the
/// same origin as the page (`API_BASE_URL` empty). In development `flutter run`
/// serves the app on another port and `--dart-define=API_BASE_URL=...` points
/// at the backend (which then allows that origin with `CORS_ALLOW_ORIGINS`).
@immutable
final class ApiEndpoint {
  const ApiEndpoint._(this.base);

  /// Builds the endpoint from the `API_BASE_URL` value [baseUrl].
  ///
  /// An empty value means the origin of [page] (the address of the page,
  /// `Uri.base` by default). Throws an [ArgumentError] naming `API_BASE_URL`
  /// when the value is not an absolute http(s) URL without query or fragment,
  /// and a [StateError] when it is empty and the page has no http origin.
  factory ApiEndpoint.fromBaseUrl(String baseUrl, {Uri? page}) {
    final trimmed = baseUrl.trim();
    if (trimmed.isEmpty) {
      final origin = page ?? Uri.base;
      if (!_isHttp(origin)) {
        throw StateError(
          'API_BASE_URL is empty and the page has no http origin: $origin',
        );
      }
      return ApiEndpoint._(Uri.parse(origin.origin));
    }
    final uri = Uri.tryParse(trimmed);
    if (uri == null ||
        !_isHttp(uri) ||
        uri.host.isEmpty ||
        uri.hasQuery ||
        uri.hasFragment ||
        uri.userInfo.isNotEmpty) {
      throw ArgumentError.value(
        baseUrl,
        'API_BASE_URL',
        'Use an absolute http(s) URL such as http://localhost:8000',
      );
    }
    return ApiEndpoint._(uri);
  }

  /// Base URL of the API (scheme, host, port and an optional path prefix).
  final Uri base;

  /// The URL of the route [path] (such as `/chat`), under the path prefix of
  /// [base] if it has one.
  Uri resolve(String path) {
    final prefix = base.path.endsWith('/')
        ? base.path.substring(0, base.path.length - 1)
        : base.path;
    final route = path.startsWith('/') ? path : '/$path';
    return base.replace(path: '$prefix$route');
  }

  static bool _isHttp(Uri uri) => uri.isScheme('http') || uri.isScheme('https');

  @override
  bool operator ==(Object other) => other is ApiEndpoint && other.base == base;

  @override
  int get hashCode => base.hashCode;

  @override
  String toString() => 'ApiEndpoint($base)';
}
