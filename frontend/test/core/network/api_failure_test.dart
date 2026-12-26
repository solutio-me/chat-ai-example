import 'dart:convert';

import 'package:barber_house_demo/core/network/api_failure.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../support/fixtures.dart';

void main() {
  group('ApiHttpFailure.fromResponse', () {
    test('takes code and message from the error envelope', () {
      final body = jsonEncode(readFixtureJson('errors/message_too_long.json'));
      final failure = ApiHttpFailure.fromResponse(413, body);
      expect(failure.statusCode, 413);
      expect(failure.code, ApiErrorCode.messageTooLong);
      expect(
        failure.message,
        'Your message is too long. Please keep it under 2000 characters.',
      );
    });

    test('reads the invalid_request fixture', () {
      final body = jsonEncode(readFixtureJson('errors/invalid_request.json'));
      expect(
        ApiHttpFailure.fromResponse(422, body).code,
        ApiErrorCode.invalidRequest,
      );
    });

    test('falls back to a text chosen by status without an envelope', () {
      final cases = {
        413: ApiErrorCode.messageTooLong,
        422: ApiErrorCode.invalidRequest,
        404: ApiErrorCode.notFound,
        429: ApiErrorCode.rateLimited,
        500: ApiErrorCode.internalError,
        502: ApiErrorCode.internalError,
      };
      for (final MapEntry(key: status, value: code) in cases.entries) {
        final failure = ApiHttpFailure.fromResponse(
          status,
          '<html>Bad gateway</html>',
        );
        expect(failure.code, code, reason: '$status');
        expect(failure.message, isNot(contains('<html>')), reason: '$status');
        expect(failure.message, isNotEmpty, reason: '$status');
      }
    });

    test('never shows a long or multi-line server message', () {
      final trace = jsonEncode({
        'error': {
          'code': 'internal_error',
          'message': 'Traceback (most recent call last):\n  File "app.py"',
        },
      });
      final failure = ApiHttpFailure.fromResponse(500, trace);
      expect(failure.code, ApiErrorCode.internalError);
      expect(failure.message, ApiFailureText.generic);

      final long = jsonEncode({
        'error': {'code': 'internal_error', 'message': 'x' * 400},
      });
      expect(
        ApiHttpFailure.fromResponse(500, long).message,
        ApiFailureText.generic,
      );
    });
  });

  group('ApiErrorEnvelope.tryParse', () {
    test('returns null for bodies outside the contract', () {
      for (final body in [
        '',
        'not json',
        '{"detail": "x"}',
        '{"error": "boom"}',
        '{"error": {"code": "", "message": "x"}}',
        '{"error": {"code": 1, "message": "x"}}',
      ]) {
        expect(ApiErrorEnvelope.tryParse(body), isNull, reason: body);
      }
    });
  });

  test('client failures carry their codes', () {
    expect(const ApiNetworkFailure().code, ApiErrorCode.network);
    expect(
      const ApiNetworkFailure.connectionLost().code,
      ApiErrorCode.connectionLost,
    );
    expect(const ApiTimeoutFailure().code, ApiErrorCode.timeout);
    expect(const ApiProtocolFailure().code, ApiErrorCode.invalidResponse);
    expect(const ApiCancelledFailure().code, ApiErrorCode.cancelled);
  });
}
