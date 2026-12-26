/// Small, dependency-free date and money formatting for the demo UI.
///
/// The UI text is English only, so `intl` is not needed. Every function takes
/// a business wall time (see `BusinessTime.wall`) and reads its fields as is.
abstract final class DemoFormat {
  static const _weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  static const _months = [
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec',
  ];

  /// Formats a time of day, such as `3:00 PM` or `11:30 AM`.
  static String time(DateTime wall) {
    final hour12 = wall.hour % 12 == 0 ? 12 : wall.hour % 12;
    final minutes = wall.minute.toString().padLeft(2, '0');
    final suffix = wall.hour < 12 ? 'AM' : 'PM';
    return '$hour12:$minutes $suffix';
  }

  /// Formats a day, such as `Fri, Jun 19`.
  static String day(DateTime wall) =>
      '${_weekdays[wall.weekday - 1]}, ${_months[wall.month - 1]} ${wall.day}';

  /// Formats a day and a time, such as `Fri, Jun 19 · 3:00 PM`.
  static String dayAndTime(DateTime wall) => '${day(wall)} · ${time(wall)}';

  /// Formats whole US dollars, such as `$25`.
  static String usd(int amount) => '\$$amount';
}
