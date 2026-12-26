import 'package:fetch_client/fetch_client.dart';
import 'package:http/http.dart' as http;

/// `fetch` client: streams response bodies in the browser.
///
/// `cors` mode (the package default is `no-cors`, whose responses are
/// opaque) works for the same origin and for the dev origins the backend
/// allows. `no-store` keeps the browser cache out of the live panel data.
http.Client createApiHttpClient() =>
    FetchClient(mode: RequestMode.cors, cache: RequestCache.noStore);
