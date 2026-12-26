import 'package:http/http.dart' as http;

import 'http_client_factory_io.dart'
    if (dart.library.js_interop) 'http_client_factory_web.dart'
    as platform;

/// Creates the HTTP client the API calls go through.
///
/// On the web it is a `fetch`-based client: `EventSource` only does GET and
/// the default `BrowserClient` of `package:http` (XMLHttpRequest) hands the
/// body over only when the response is complete, so the tokens of
/// `POST /chat` would all arrive at the end. `fetch` reads the body as a
/// `ReadableStream`, chunk by chunk (decision of the F1 spike, ticket #23).
/// Elsewhere (unit tests on the Dart VM) it is the `dart:io` client, which
/// also streams.
http.Client createApiHttpClient() => platform.createApiHttpClient();
