import 'package:flutter/foundation.dart';

/// Lifecycle of a booking (contract §3.1 `status`).
enum AppointmentStatus { booked, cancelled }

/// A booking as shown in the chat (confirmation card) and in the staff panel.
///
/// Mirrors `AppointmentCard` of `docs/api-contract.md` §3.1. [startAt] and
/// [endAt] are instants; turn them into business wall time with
/// `BusinessTime.wall` before formatting.
@immutable
final class AppointmentCard {
  /// Creates an immutable appointment card.
  const AppointmentCard({
    required this.confirmationId,
    required this.customerName,
    required this.service,
    required this.startAt,
    required this.endAt,
    required this.priceUsd,
    this.status = AppointmentStatus.booked,
  });

  /// `confirmation_id`, such as `apt_0001`.
  final String confirmationId;

  /// Name the customer gave in the chat.
  final String customerName;

  /// Human label of the service: `Haircut`, `Beard trim`, `Haircut + beard`.
  final String service;

  /// Start instant (`start_at`).
  final DateTime startAt;

  /// End instant (`end_at`).
  final DateTime endAt;

  /// Price in whole US dollars (`price_usd`).
  final int priceUsd;

  /// Whether the booking still stands.
  final AppointmentStatus status;

  /// Length of the service, derived from [startAt] and [endAt].
  Duration get duration => endAt.difference(startAt);

  @override
  bool operator ==(Object other) =>
      other is AppointmentCard &&
      other.confirmationId == confirmationId &&
      other.customerName == customerName &&
      other.service == service &&
      other.startAt.isAtSameMomentAs(startAt) &&
      other.endAt.isAtSameMomentAs(endAt) &&
      other.priceUsd == priceUsd &&
      other.status == status;

  @override
  int get hashCode => Object.hash(
    confirmationId,
    customerName,
    service,
    startAt.millisecondsSinceEpoch,
    endAt.millisecondsSinceEpoch,
    priceUsd,
    status,
  );

  @override
  String toString() =>
      'AppointmentCard($confirmationId, $customerName, $service, '
      '${startAt.toUtc().toIso8601String()}, ${status.name})';
}
