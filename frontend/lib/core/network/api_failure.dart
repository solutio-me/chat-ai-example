import 'dart:convert';

/// Error codes seen by the app: the server codes of `docs/api-contract.md`
/// §5 plus the ones the client produces itself when the server cannot say
/// anything (no connection, timeout, broken stream).
abstract final class ApiErrorCode {
  /// Server: invalid body or field (HTTP 422).
  static const invalidRequest = 'invalid_request';

  /// Server: `message` over 2000 characters (HTTP 413).
  static const messageTooLong = 'message_too_long';

  /// Server: the Anthropic API rate limit was hit (HTTP 429 or stream event).
  static const rateLimited = 'rate_limited';

  /// Server: the call to Claude failed after the stream opened.
  static const upstreamError = 'upstream_error';

  /// Server: unexpected error (HTTP 500).
  static const internalError = 'internal_error';

  /// Server: no such route or resource (HTTP 404).
  static const notFound = 'not_found';

  /// Client: the server could not be reached.
  static const network = 'network_error';

  /// Client: the server took too long to answer, or went silent mid-stream.
  static const timeout = 'timeout';

  /// Client: the stream ended before its terminal `done`/`error` event.
  static const connectionLost = 'connection_lost';

  /// Client: the server answered something outside the contract.
  static const invalidResponse = 'invalid_response';

  /// Client: the request was cancelled (new message sent, page closed).
  static const cancelled = 'cancelled';
}

/// A failed API call, with a [message] that is safe to show on screen.
///
/// The [message] never carries a stack trace, a URL or a secret: it comes
/// from the error envelope of the server (`{"error": {"code", "message"}}`)
/// or from the fixed English texts below.
sealed class ApiFailure implements Exception {
  const ApiFailure(this.code, this.message);

  /// Machine-readable code, one of [ApiErrorCode].
  final String code;

  /// Human-readable text for the customer or the staff panel.
  final String message;

  @override
  String toString() => '$runtimeType($code)';
}

/// The server answered with an error status (4xx or 5xx).
final class ApiHttpFailure extends ApiFailure {
  const ApiHttpFailure(this.statusCode, super.code, super.message);

  /// Builds the failure from an error response: the code and message of its
  /// error envelope when it has a valid one, else a text chosen by status.
  factory ApiHttpFailure.fromResponse(int statusCode, String body) {
    final envelope = ApiErrorEnvelope.tryParse(body);
    final (code, message) = _fallback(statusCode);
    if (envelope == null) {
      return ApiHttpFailure(statusCode, code, message);
    }
    return ApiHttpFailure(
      statusCode,
      envelope.code,
      envelope.isDisplayable ? envelope.message : message,
    );
  }

  /// The HTTP status of the response.
  final int statusCode;

  static (String, String) _fallback(int statusCode) => switch (statusCode) {
    413 => (
      ApiErrorCode.messageTooLong,
      'Your message is too long. Please keep it under 2000 characters.',
    ),
    400 || 422 => (
      ApiErrorCode.invalidRequest,
      "That message couldn't be sent. Please check it and try again.",
    ),
    404 => (
      ApiErrorCode.notFound,
      "The assistant isn't available at this address.",
    ),
    429 => (
      ApiErrorCode.rateLimited,
      'The assistant is busy right now. Please try again in a moment.',
    ),
    _ => (ApiErrorCode.internalError, ApiFailureText.generic),
  };
}

/// The server could not be reached, or the connection dropped.
final class ApiNetworkFailure extends ApiFailure {
  const ApiNetworkFailure()
    : super(
        ApiErrorCode.network,
        "Can't reach the Barber House assistant right now. "
        'Check your connection and try again.',
      );

  /// The connection dropped while a reply was streaming.
  const ApiNetworkFailure.connectionLost()
    : super(
        ApiErrorCode.connectionLost,
        'The connection dropped before the reply finished. Please try again.',
      );
}

/// The server took too long to answer, or went silent while streaming.
final class ApiTimeoutFailure extends ApiFailure {
  const ApiTimeoutFailure()
    : super(
        ApiErrorCode.timeout,
        'The assistant is taking too long to answer. Please try again.',
      );
}

/// The server answered something the contract does not allow.
final class ApiProtocolFailure extends ApiFailure {
  const ApiProtocolFailure()
    : super(ApiErrorCode.invalidResponse, ApiFailureText.generic);
}

/// The request was cancelled on purpose (new message, page closed).
final class ApiCancelledFailure extends ApiFailure {
  const ApiCancelledFailure()
    : super(ApiErrorCode.cancelled, 'This reply was cancelled.');
}

/// Shared texts of the failures.
abstract final class ApiFailureText {
  /// Same text as the `upstream_error` fixture of the contract.
  static const generic = 'Something went wrong. Please try again.';
}

/// The error envelope of the contract: `{"error": {"code", "message"}}`.
final class ApiErrorEnvelope {
  const ApiErrorEnvelope(this.code, this.message);

  /// Parses [body], or returns `null` when it is not a valid envelope (an
  /// HTML error page from a proxy, an empty body, truncated JSON).
  static ApiErrorEnvelope? tryParse(String body) {
    final Object? json;
    try {
      json = jsonDecode(body);
    } on FormatException {
      return null;
    }
    return switch (json) {
      {'error': {'code': final String code, 'message': final String message}}
          when code.isNotEmpty =>
        ApiErrorEnvelope(code, message),
      _ => null,
    };
  }

  /// Longest server message shown as is; a longer one is replaced by a fixed
  /// text, so a leaked trace never reaches the screen.
  static const maxDisplayableLength = 280;

  final String code;
  final String message;

  /// Whether [message] is short and single-line enough to show on screen.
  bool get isDisplayable =>
      message.trim().isNotEmpty &&
      message.length <= maxDisplayableLength &&
      !message.contains('\n');
}
