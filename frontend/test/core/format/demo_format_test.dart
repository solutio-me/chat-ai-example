import 'package:barber_house_demo/core/format/demo_format.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('DemoFormat', () {
    test('formats times in 12-hour English', () {
      expect(DemoFormat.time(DateTime.utc(2026, 6, 19, 15)), '3:00 PM');
      expect(DemoFormat.time(DateTime.utc(2026, 6, 19, 0, 5)), '12:05 AM');
      expect(DemoFormat.time(DateTime.utc(2026, 6, 19, 12, 30)), '12:30 PM');
    });

    test('formats days and money', () {
      expect(DemoFormat.day(DateTime.utc(2026, 6, 19)), 'Fri, Jun 19');
      expect(
        DemoFormat.dayAndTime(DateTime.utc(2026, 6, 20, 9)),
        'Sat, Jun 20 · 9:00 AM',
      );
      expect(DemoFormat.usd(35), r'$35');
    });
  });
}
