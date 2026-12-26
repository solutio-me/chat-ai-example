import 'package:barber_house_demo/core/time/business_time.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('Phoenix wall time is UTC-7 all year', () {
    const bt = BusinessTime.phoenix;
    final instant = DateTime.parse('2026-06-19T15:00:00-07:00');

    expect(bt.wall(instant).hour, 15);
    expect(bt.instantAt(2026, 6, 19, 15), instant);
    expect(bt.wall(DateTime.parse('2026-01-10T09:00:00-07:00')).hour, 9);
  });
}
