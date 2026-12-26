import 'package:flutter/foundation.dart';

/// One event of a `text/event-stream` body, after the framing was parsed.
///
/// [data] is the raw text of the `data:` lines joined with `\n`: decoding the
/// JSON payload of `docs/api-contract.md` §1.5 is the caller's job.
@immutable
final class SseEvent {
  /// Creates an event named [event] carrying [data].
  const SseEvent({this.event = defaultEvent, required this.data, this.id});

  /// Name of an event sent without an `event:` field.
  static const defaultEvent = 'message';

  /// Value of the `event:` field, or [defaultEvent].
  final String event;

  /// The `data:` lines of the event, joined with `\n`.
  final String data;

  /// The last `id:` seen on the stream, if any (the SSE "last event ID").
  final String? id;

  @override
  bool operator ==(Object other) =>
      other is SseEvent &&
      other.event == event &&
      other.data == data &&
      other.id == id;

  @override
  int get hashCode => Object.hash(event, data, id);

  @override
  String toString() => 'SseEvent($event, ${data.length} chars)';
}
