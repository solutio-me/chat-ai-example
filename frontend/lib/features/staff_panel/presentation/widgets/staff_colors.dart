import 'package:flutter/painting.dart';

import '../../../../core/domain/handoff_card.dart';

/// Colors of the staff panel. Every text and background pair keeps a
/// contrast of at least 7:1 (WCAG AAA) so it stays readable on video.
abstract final class StaffColors {
  /// Background tint and border of a card that just arrived.
  static const freshTint = Color(0xFFFFF6E5);
  static const freshBorder = Color(0xFFB07D2B);

  /// The "New" pill on a card that just arrived.
  static const freshPill = Color(0xFF6A4810);
  static const onFreshPill = Color(0xFFFFFFFF);

  /// Context box inside a handoff card.
  static const contextBackground = Color(0xFFF5F2ED);

  /// "Confirmed" pill of a booking.
  static const confirmedBackground = Color(0xFFE3F1E6);
  static const onConfirmed = Color(0xFF14532D);

  /// "Cancelled" pill of a booking.
  static const cancelledBackground = Color(0xFFECEFF1);
  static const onCancelled = Color(0xFF37474F);

  /// Background and text of the reason chip of a handoff.
  static (Color background, Color text) reason(HandoffReason reason) =>
      switch (reason) {
        HandoffReason.refund || HandoffReason.complaint => (
          const Color(0xFFFBE4E2),
          const Color(0xFF7A1A14),
        ),
        HandoffReason.lateCancellation => (
          const Color(0xFFFFF0D6),
          const Color(0xFF6A4810),
        ),
        HandoffReason.outOfScope => (
          const Color(0xFFE6ECF3),
          const Color(0xFF26323F),
        ),
      };
}

/// English label of a handoff reason, such as `Refund`.
String reasonLabel(HandoffReason reason) => switch (reason) {
  HandoffReason.refund => 'Refund',
  HandoffReason.complaint => 'Complaint',
  HandoffReason.lateCancellation => 'Late cancellation',
  HandoffReason.outOfScope => 'Out of scope',
};
