import 'package:flutter/foundation.dart';

/// Why the agent handed the conversation to a person (contract §3.2 `reason`).
enum HandoffReason {
  refund('refund'),
  complaint('complaint'),
  lateCancellation('late_cancellation'),
  outOfScope('out_of_scope');

  const HandoffReason(this.wire);

  /// The value used on the wire.
  final String wire;
}

/// State of a handoff in the staff queue (contract §3.2 `status`).
enum HandoffStatus { queued }

/// A transfer to a staff member, with the summary written by the agent.
///
/// Mirrors `HandoffCard` of `docs/api-contract.md` §3.2.
@immutable
final class HandoffCard {
  /// Creates an immutable handoff card.
  const HandoffCard({
    required this.handoffId,
    required this.reason,
    required this.summary,
    required this.createdAt,
    this.customerName,
    this.status = HandoffStatus.queued,
  });

  /// `handoff_id`, such as `ho_0001`.
  final String handoffId;

  /// Customer name, or `null` when the customer did not give one.
  final String? customerName;

  /// What the customer asked for.
  final HandoffReason reason;

  /// Summary written by the agent for the staff member (never empty).
  final String summary;

  /// Creation instant (`created_at`).
  final DateTime createdAt;

  /// Queue state.
  final HandoffStatus status;

  @override
  bool operator ==(Object other) =>
      other is HandoffCard &&
      other.handoffId == handoffId &&
      other.customerName == customerName &&
      other.reason == reason &&
      other.summary == summary &&
      other.createdAt.isAtSameMomentAs(createdAt) &&
      other.status == status;

  @override
  int get hashCode => Object.hash(
    handoffId,
    customerName,
    reason,
    summary,
    createdAt.millisecondsSinceEpoch,
    status,
  );

  @override
  String toString() =>
      'HandoffCard($handoffId, $customerName, ${reason.wire}, ${status.name})';
}
