import '../domain/appointment_card.dart';
import '../domain/handoff_card.dart';

/// JSON mapping of the cards of `docs/api-contract.md` §3.
///
/// Throws a [FormatException] when a payload does not match the contract.
abstract final class CardJson {
  /// Parses an `AppointmentCard` (§3.1).
  static AppointmentCard appointment(Object? json) => switch (json) {
    {
      'confirmation_id': final String confirmationId,
      'customer_name': final String customerName,
      'service': final String service,
      'start_at': final String startAt,
      'end_at': final String endAt,
      'price_usd': final int priceUsd,
      'status': final String status,
    } =>
      AppointmentCard(
        confirmationId: confirmationId,
        customerName: customerName,
        service: service,
        startAt: _instant(startAt, 'start_at'),
        endAt: _instant(endAt, 'end_at'),
        priceUsd: priceUsd,
        status: _byName(AppointmentStatus.values, status, 'status'),
      ),
    _ => throw FormatException('Invalid AppointmentCard: $json'),
  };

  /// Parses a `HandoffCard` (§3.2). `customer_name` may be `null`.
  static HandoffCard handoff(Object? json) => switch (json) {
    {
      'handoff_id': final String handoffId,
      'reason': final String reason,
      'summary': final String summary,
      'created_at': final String createdAt,
      'status': final String status,
    }
        when summary.isNotEmpty =>
      HandoffCard(
        handoffId: handoffId,
        customerName:
            (json as Map<String, Object?>)['customer_name'] as String?,
        reason: HandoffReason.values.firstWhere(
          (r) => r.wire == reason,
          orElse: () =>
              throw FormatException('Unknown handoff reason: $reason'),
        ),
        summary: summary,
        createdAt: _instant(createdAt, 'created_at'),
        status: _byName(HandoffStatus.values, status, 'status'),
      ),
    _ => throw FormatException('Invalid HandoffCard: $json'),
  };

  /// Parses the body of `GET /appointments` (§6).
  static List<AppointmentCard> appointmentList(Object? json) => switch (json) {
    {'appointments': final List<Object?> items} => [
      for (final item in items) appointment(item),
    ],
    _ => throw FormatException('Invalid appointments body: $json'),
  };

  /// Parses the body of `GET /handoffs` (§7).
  static List<HandoffCard> handoffList(Object? json) => switch (json) {
    {'handoffs': final List<Object?> items} => [
      for (final item in items) handoff(item),
    ],
    _ => throw FormatException('Invalid handoffs body: $json'),
  };

  static DateTime _instant(String value, String field) {
    final parsed = DateTime.tryParse(value);
    if (parsed == null || !parsed.isUtc) {
      throw FormatException('$field must be ISO 8601 with an offset', value);
    }
    return parsed;
  }

  static T _byName<T extends Enum>(List<T> values, String name, String field) =>
      values.asNameMap()[name] ??
      (throw FormatException('Unknown $field: $name'));
}
