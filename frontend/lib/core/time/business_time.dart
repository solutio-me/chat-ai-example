import 'package:flutter/foundation.dart';

/// Converts between instants and the wall clock of the business.
///
/// The contract uses `BUSINESS_TZ = America/Phoenix`, which is UTC-07:00 all
/// year (no daylight saving), so a fixed offset is exact and needs no
/// time-zone database.
@immutable
final class BusinessTime {
  /// Creates a converter for a fixed [utcOffset].
  const BusinessTime(this.utcOffset);

  /// America/Phoenix: UTC-07:00, no DST.
  static const phoenix = BusinessTime(Duration(hours: -7));

  /// Offset of the business wall clock from UTC.
  final Duration utcOffset;

  /// The business wall time of [instant].
  ///
  /// The result is a UTC `DateTime` whose fields (`hour`, `day`...) read as
  /// the business wall clock: format it, never compare it with an instant.
  DateTime wall(DateTime instant) => instant.toUtc().add(utcOffset);

  /// The instant at a given business wall-clock time.
  DateTime instantAt(
    int year,
    int month,
    int day,
    int hour, [
    int minute = 0,
  ]) => DateTime.utc(year, month, day, hour, minute).subtract(utcOffset);
}
