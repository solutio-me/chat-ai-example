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

  /// The message text field of the chat.
  static const chatInput = 'chat-input';

  /// The send button of the chat.
  static const chatSend = 'chat-send';

  /// The scrolling list of chat messages.
  static const chatMessages = 'chat-messages';

  /// The "typing..." indicator shown while the agent works.
  static const chatTyping = 'chat-typing';

  /// The inline error shown when a reply fails.
  static const chatError = 'chat-error';

  /// The "Try again" button of the inline error.
  static const chatRetry = 'chat-retry';

  /// The "Idioma da interface" picker in the header.
  static const languagePicker = 'language-picker';

  /// The picker option of the language [tag] (`en`, `pt-BR`, `es`).
  static String languageOption(String tag) => 'language-option-$tag';

  /// The [n]th customer bubble, counted from 1.
  static String customerMessage(int n) => 'chat-customer-message-$n';

  /// The [n]th agent bubble, counted from 1. Read the latest reply with
  /// `[...document.querySelectorAll('[flt-semantics-identifier^="chat-agent-message-"]')].at(-1)`.
  static String agentMessage(int n) => 'chat-agent-message-$n';

  /// The booking confirmation card of [confirmationId] (`apt_0001`).
  static String appointmentCard(String confirmationId) =>
      'chat-appointment-$confirmationId';

  /// The "passed to our team" notice of [handoffId] (`ho_0001`).
  static String handoffNotice(String handoffId) => 'chat-handoff-$handoffId';
}
