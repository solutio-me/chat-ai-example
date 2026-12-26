import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/app_config.dart';
import '../time/business_time.dart';

/// Build-time configuration. Override it in tests.
final appConfigProvider = Provider<AppConfig>(
  (ref) => AppConfig.fromEnvironment(),
);

/// Wall clock of the business: format card times with
/// `DemoFormat.time(ref.watch(businessTimeProvider).wall(card.startAt))`.
final businessTimeProvider = Provider<BusinessTime>(
  (ref) => ref.watch(appConfigProvider).businessTime,
);
