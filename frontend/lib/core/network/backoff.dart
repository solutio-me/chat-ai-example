/// Exponential delays between reconnection attempts: [initial], then twice
/// the previous delay, never more than [max]. [reset] after a connection
/// that worked, so the next drop retries quickly again.
final class Backoff {
  /// Creates a backoff starting at [initial] and capped at [max].
  Backoff({
    this.initial = const Duration(milliseconds: 500),
    this.max = const Duration(seconds: 10),
    this.factor = 2,
  }) : assert(initial > Duration.zero, 'initial must be positive'),
       assert(max >= initial, 'max must be at least initial'),
       assert(factor >= 1, 'factor must be at least 1');

  /// First delay after a working connection.
  final Duration initial;

  /// Longest delay.
  final Duration max;

  /// Growth of the delay between two failed attempts.
  final double factor;

  Duration? _last;

  /// The delay to wait before the next attempt.
  Duration next() {
    final last = _last;
    final next = last == null ? initial : last * factor;
    return _last = next > max ? max : next;
  }

  /// Starts again from [initial].
  void reset() => _last = null;
}
