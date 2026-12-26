/// Stable identifiers for the main controls, shared by widget tests and the
/// QA in the browser.
///
/// Flutter web paints on a canvas, so the DOM only exposes what the semantics
/// tree describes. Each id is used twice: as a `ValueKey` (widget tests) and
/// as `Semantics.identifier`, which the web engine renders as the
/// `flt-semantics-identifier` attribute, for example
/// `document.querySelector('[flt-semantics-identifier="demo-badge"]')`.
abstract final class AutomationIds {
  /// The app header with the business name.
  static const shellHeader = 'shell-header';

  /// The fixed "demo with fictional data" badge.
  static const demoBadge = 'demo-badge';

  /// The customer chat area (left, or top when stacked).
  static const chatArea = 'chat-area';

  /// The staff panel area (right, or bottom when stacked).
  static const staffPanel = 'staff-panel';

  /// Reserved for F2: the message text field.
  static const chatInput = 'chat-input';

  /// Reserved for F2: the send button.
  static const chatSend = 'chat-send';
}
