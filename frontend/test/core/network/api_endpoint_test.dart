import 'package:barber_house_demo/core/network/api_endpoint.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('ApiEndpoint.fromBaseUrl', () {
    test('empty means the origin of the page', () {
      final endpoint = ApiEndpoint.fromBaseUrl(
        '',
        page: Uri.parse('http://localhost:8000/some/route?x=1#/chat'),
      );
      expect(
        endpoint.resolve('/chat'),
        Uri.parse('http://localhost:8000/chat'),
      );
    });

    test('uses the given base URL', () {
      final endpoint = ApiEndpoint.fromBaseUrl('http://127.0.0.1:8787');
      expect(
        endpoint.resolve('/handoffs'),
        Uri.parse('http://127.0.0.1:8787/handoffs'),
      );
    });

    test('keeps a path prefix and ignores a trailing slash', () {
      for (final base in ['https://demo.test/api', 'https://demo.test/api/']) {
        expect(
          ApiEndpoint.fromBaseUrl(base).resolve('/events'),
          Uri.parse('https://demo.test/api/events'),
          reason: base,
        );
      }
      expect(
        ApiEndpoint.fromBaseUrl('https://demo.test/api').resolve('health'),
        Uri.parse('https://demo.test/api/health'),
      );
    });

    test('rejects values that are not an absolute http(s) URL', () {
      for (final bad in [
        'localhost:8000',
        'ftp://demo.test',
        '/api',
        'http://demo.test?x=1',
        'http://demo.test#top',
        'http://user:pass@demo.test',
        'http://',
      ]) {
        expect(
          () => ApiEndpoint.fromBaseUrl(bad),
          throwsA(
            isA<ArgumentError>().having((e) => e.name, 'name', 'API_BASE_URL'),
          ),
          reason: bad,
        );
      }
    });

    test('empty on a page without an http origin is an error', () {
      expect(
        () => ApiEndpoint.fromBaseUrl('', page: Uri.parse('file:///app/')),
        throwsStateError,
      );
    });
  });
}
