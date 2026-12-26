import 'package:barber_house_demo/core/network/backoff.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('doubles the delay up to the maximum, then resets', () {
    final backoff = Backoff(
      initial: const Duration(milliseconds: 500),
      max: const Duration(seconds: 3),
    );
    expect(
      [for (var i = 0; i < 5; i++) backoff.next().inMilliseconds],
      [500, 1000, 2000, 3000, 3000],
    );
    backoff.reset();
    expect(backoff.next(), const Duration(milliseconds: 500));
  });
}
