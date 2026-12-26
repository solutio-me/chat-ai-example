import 'package:barber_house_demo/core/config/app_config.dart';
import 'package:barber_house_demo/core/time/business_time.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('defaults to the scripted backend and the fixtures clock', () {
    final config = AppConfig.fromEnvironment();

    expect(config.backendMode, BackendMode.scripted);
    expect(config.apiBaseUrl, isEmpty);
    expect(config.demoNow, DateTime.parse('2026-06-18T13:00:00-07:00'));
    expect(config.businessTime, BusinessTime.phoenix);
  });
}
