import 'dart:async';

import '../../core/domain/appointment_card.dart';
import '../../core/domain/handoff_card.dart';
import '../../core/format/demo_format.dart';
import '../../core/time/business_time.dart';
import '../../features/chat/domain/chat_event.dart';

/// In-memory stand-in for the backend, shared by the chat and the staff panel.
///
/// It replays the section 3 flow of the spec exactly as the golden fixtures
/// of `contracts/fixtures/chat` describe it (same events, same token chunks,
/// same cards), so the screens can be built and recorded without the API:
///
/// 1. "Hi! What time do you open on Saturday, and how much is a haircut?"
/// 2. "Can I book a haircut for tomorrow afternoon?" (2:30 PM or 3:00 PM)
/// 3. "3 pm, please. My name is Alex Demo." (books `apt_0001`)
/// 4. "Last time was bad. I want a refund." (hands off `ho_0001` to Sam)
/// 5. The staff panel shows the booking and the handoff.
/// 6. "Thanks!"
///
/// Replies are deterministic: the same messages always give the same events.
class ScriptedBackend {
  /// Creates a backend whose clock is frozen at [now].
  ///
  /// [tokenDelay] paces the streamed chunks and [stepDelay] the tool calls;
  /// tests pass [Duration.zero]. With [seed], tomorrow 2:00 PM is already
  /// taken, as in the fixtures (it is not listed in the panel).
  ScriptedBackend({
    required this.now,
    this.businessTime = BusinessTime.phoenix,
    this.tokenDelay = const Duration(milliseconds: 90),
    this.stepDelay = const Duration(milliseconds: 450),
    bool seed = true,
  }) {
    if (seed) {
      _blocked.add(_tomorrowAt(14));
    }
  }

  /// The fixed clock (`NOW` of the fixtures).
  final DateTime now;

  /// Wall clock of the business, used for "tomorrow" and for texts.
  final BusinessTime businessTime;

  /// Delay between two streamed chunks.
  final Duration tokenDelay;

  /// Delay of each tool call and of the initial "typing" pause.
  final Duration stepDelay;

  final _blocked = <DateTime>{};
  final _appointments = <AppointmentCard>[];
  final _handoffs = <HandoffCard>[];
  final _sessions = <String, _Session>{};
  final _changes = StreamController<void>.broadcast();
  int _nextAppointment = 1;
  int _nextHandoff = 1;

  static const _haircut = (name: 'Haircut', minutes: 30, priceUsd: 25);
  static const _slotMinutes = 30;
  static const _afternoonStartHour = 14;
  static const _closingHour = 19;

  /// The fixtures stamp the handoff 5 seconds after `NOW`.
  static const _handoffDelay = Duration(seconds: 5);

  static final _timePattern = RegExp(r'\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b');
  static final _namePattern = RegExp(
    r'my name is ([a-z]+(?: [a-z]+)?)',
    caseSensitive: false,
  );

  /// Streams the agent reply to [message] in [sessionId].
  Stream<ChatEvent> reply(String sessionId, String message) async* {
    final text = message.trim();
    if (text.isEmpty) {
      // Validation fails before the stream opens (contract §1.2).
      yield const ErrorEvent(
        code: 'invalid_request',
        message: 'Please type a message.',
      );
      return;
    }

    final session = _sessions.putIfAbsent(sessionId, _Session.new);
    final lower = text.toLowerCase();
    final name = _namePattern.firstMatch(text)?.group(1);
    if (name != null) {
      session.customerName = _titleCase(name);
    }

    yield const TypingEvent();
    await _pause(stepDelay);

    if (lower.contains('refund')) {
      yield* _handoff(session, text, HandoffReason.refund);
    } else if (lower.contains('complain')) {
      yield* _handoff(session, text, HandoffReason.complaint);
    } else if (_timePattern.hasMatch(lower) &&
        (session.offeredSlots.isNotEmpty || lower.contains('book'))) {
      yield* _book(session, lower);
    } else if (lower.contains('book') || lower.contains('appointment')) {
      yield* _offerSlots(session);
    } else if (lower.contains('open') ||
        lower.contains('hours') ||
        lower.contains('how much') ||
        lower.contains('price')) {
      yield* _chunks([
        "On Saturdays we're open ",
        'from 9 AM to 3 PM. ',
        'A haircut is ${DemoFormat.usd(_haircut.priceUsd)} ',
        '(${_haircut.minutes} minutes). ',
        'Anything else I can help with?',
      ]);
    } else if (lower.contains('thank')) {
      final booking = session.booking;
      yield* _chunks([
        "You're welcome! ",
        if (booking == null)
          'Have a great day.'
        else
          'See you ${_relativeDay(booking.startAt)}.',
      ]);
    } else {
      yield* _chunks([
        'I can help with our hours, prices and bookings. ',
        'For anything else, ',
        'I can ask a person from our team.',
      ]);
    }
    yield const DoneEvent();
  }

  /// Emits the handoff queue (newest first) now and after every change.
  Stream<List<HandoffCard>> watchHandoffs() =>
      _watch(() => List<HandoffCard>.unmodifiable(_handoffs.reversed));

  /// Emits the bookings (soonest first) now and after every change.
  Stream<List<AppointmentCard>> watchAppointments() => _watch(() {
    final sorted = [..._appointments]
      ..sort((a, b) => a.startAt.compareTo(b.startAt));
    return List<AppointmentCard>.unmodifiable(sorted);
  });

  /// Releases the change notifier.
  Future<void> dispose() => _changes.close();

  Stream<ChatEvent> _offerSlots(_Session session) async* {
    yield* _tool('get_free_slots');
    final free = _freeAfternoonSlots().take(2).toList();
    session.offeredSlots = free;
    if (free.isEmpty) {
      yield* _chunks(['Sorry, ', 'tomorrow afternoon is fully booked.']);
      return;
    }
    yield* _chunks([
      'Sure! ',
      'Tomorrow afternoon I have ',
      '${free.map(_time).join(' or ')} ',
      'open for a ${_haircut.name.toLowerCase()}. ',
      'Which one works for you?',
    ]);
  }

  Stream<ChatEvent> _book(_Session session, String lower) async* {
    final match = _timePattern.firstMatch(lower)!;
    final hour12 = int.parse(match.group(1)!);
    final minute = int.parse(match.group(2) ?? '0');
    final hour = (hour12 % 12) + (match.group(3) == 'pm' ? 12 : 0);
    final startAt = _tomorrowAt(hour, minute);

    yield const ToolEvent(name: 'book_appointment', status: ToolStatus.running);
    await _pause(stepDelay);

    if (!_isFree(startAt)) {
      yield const ToolEvent(name: 'book_appointment', status: ToolStatus.error);
      yield* _chunks([
        'Sorry, ',
        '${_time(startAt)} is not available. ',
        'Ask me for free times and I will suggest some.',
      ]);
      return;
    }

    final card = AppointmentCard(
      confirmationId: 'apt_${_pad(_nextAppointment++)}',
      customerName: session.customerName ?? 'Guest',
      service: _haircut.name,
      startAt: startAt,
      endAt: startAt.add(Duration(minutes: _haircut.minutes)),
      priceUsd: _haircut.priceUsd,
    );
    _appointments.add(card);
    session
      ..booking = card
      ..offeredSlots = const [];
    _notifyChanged();

    yield const ToolEvent(name: 'book_appointment', status: ToolStatus.ok);
    yield AppointmentEvent(card);
    final who = session.customerName == null
        ? ''
        : ', ${session.customerName!.split(' ').first}';
    yield* _chunks([
      "You're booked$who! ",
      '${card.service} ${_relativeDay(startAt)} at ${_time(startAt)} ',
      'for ${DemoFormat.usd(card.priceUsd)}. ',
      'See you then!',
    ]);
  }

  Stream<ChatEvent> _handoff(
    _Session session,
    String text,
    HandoffReason reason,
  ) async* {
    yield const ToolEvent(name: 'handoff_to_human', status: ToolStatus.running);
    await _pause(stepDelay);

    final customer = session.customerName == null
        ? 'The customer'
        : 'Customer ${session.customerName}';
    final booking = session.booking;
    final bookingLine = booking == null
        ? ''
        : ' Has a ${booking.service.toLowerCase()} booked for '
              '${_dayNoComma(booking.startAt)}, ${_time(booking.startAt)}.';
    final summary = switch (reason) {
      HandoffReason.refund =>
        '$customer requests a refund, citing a bad previous visit.'
            '$bookingLine Needs a staff decision on the refund.',
      _ =>
        '$customer has a complaint about a previous visit.'
            '$bookingLine Needs a staff follow-up.',
    };
    final card = HandoffCard(
      handoffId: 'ho_${_pad(_nextHandoff++)}',
      customerName: session.customerName,
      reason: reason,
      summary: summary,
      createdAt: now.add(_handoffDelay),
    );
    _handoffs.add(card);
    _notifyChanged();

    yield const ToolEvent(name: 'handoff_to_human', status: ToolStatus.ok);
    yield HandoffEvent(card);
    yield* _chunks([
      "I'm sorry to hear that. ",
      if (reason == HandoffReason.refund) "I can't process refunds myself, ",
      if (reason == HandoffReason.refund)
        "but I've passed this to Sam "
      else
        "I've passed this to Sam ",
      'on our team, ',
      "who'll follow up with you shortly.",
    ]);
  }

  Stream<ChatEvent> _tool(String name) async* {
    yield ToolEvent(name: name, status: ToolStatus.running);
    await _pause(stepDelay);
    yield ToolEvent(name: name, status: ToolStatus.ok);
  }

  Stream<ChatEvent> _chunks(List<String> chunks) async* {
    for (final chunk in chunks) {
      await _pause(tokenDelay);
      yield TokenEvent(chunk);
    }
  }

  /// Emits [snapshot] on listen and after every change.
  ///
  /// Built on a plain controller rather than an `async*` generator: a
  /// generator parked in `await for` only finishes its cancel on the next
  /// event, so a listener could never cancel a quiet stream.
  Stream<List<T>> _watch<T>(List<T> Function() snapshot) {
    StreamSubscription<void>? changes;
    late final StreamController<List<T>> controller;
    controller = StreamController<List<T>>(
      onListen: () {
        controller.add(snapshot());
        changes = _changes.stream.listen(
          (_) => controller.add(snapshot()),
          onDone: controller.close,
        );
      },
      onCancel: () => changes?.cancel(),
    );
    return controller.stream;
  }

  /// Tells the staff streams that the data changed (no-op once disposed).
  void _notifyChanged() {
    if (!_changes.isClosed) {
      _changes.add(null);
    }
  }

  Iterable<DateTime> _freeAfternoonSlots() sync* {
    for (
      var minutes = _afternoonStartHour * 60;
      minutes + _haircut.minutes <= _closingHour * 60;
      minutes += _slotMinutes
    ) {
      final slot = _tomorrowAt(minutes ~/ 60, minutes % 60);
      if (_isFree(slot)) {
        yield slot;
      }
    }
  }

  bool _isFree(DateTime startAt) {
    final wall = businessTime.wall(startAt);
    final openMinutes = wall.hour * 60 + wall.minute;
    if (openMinutes < 9 * 60 ||
        openMinutes + _haircut.minutes > _closingHour * 60) {
      return false;
    }
    final endAt = startAt.add(Duration(minutes: _haircut.minutes));
    final overlapsBlocked = _blocked.any(
      (b) =>
          startAt.isBefore(b.add(const Duration(minutes: _slotMinutes))) &&
          b.isBefore(endAt),
    );
    final overlapsBooking = _appointments.any(
      (a) =>
          a.status == AppointmentStatus.booked &&
          startAt.isBefore(a.endAt) &&
          a.startAt.isBefore(endAt),
    );
    return !overlapsBlocked && !overlapsBooking;
  }

  DateTime _tomorrowAt(int hour, [int minute = 0]) {
    final today = businessTime.wall(now);
    final tomorrow = DateTime.utc(today.year, today.month, today.day + 1);
    return businessTime.instantAt(
      tomorrow.year,
      tomorrow.month,
      tomorrow.day,
      hour,
      minute,
    );
  }

  String _relativeDay(DateTime instant) {
    final today = businessTime.wall(now);
    final day = businessTime.wall(instant);
    final diff = DateTime.utc(
      day.year,
      day.month,
      day.day,
    ).difference(DateTime.utc(today.year, today.month, today.day)).inDays;
    return switch (diff) {
      0 => 'today',
      1 => 'tomorrow',
      _ => 'on ${DemoFormat.day(day)}',
    };
  }

  String _time(DateTime instant) => DemoFormat.time(businessTime.wall(instant));

  String _dayNoComma(DateTime instant) =>
      DemoFormat.day(businessTime.wall(instant)).replaceFirst(',', '');

  static String _pad(int value) => value.toString().padLeft(4, '0');

  static Future<void> _pause(Duration duration) => duration == Duration.zero
      ? Future<void>.value()
      : Future.delayed(duration);

  static String _titleCase(String value) => value
      .split(' ')
      .map((w) => w.isEmpty ? w : '${w[0].toUpperCase()}${w.substring(1)}')
      .join(' ');
}

/// Short-term memory of one chat session.
final class _Session {
  String? customerName;
  List<DateTime> offeredSlots = const [];
  AppointmentCard? booking;
}
