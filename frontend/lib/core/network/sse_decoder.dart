import 'dart:async';
import 'dart:convert';

import 'sse_event.dart';

/// Incremental parser of the `text/event-stream` format, following the
/// WHATWG "event stream interpretation" rules (`docs/api-contract.md` §4).
///
/// Feed it text in chunks of any size with [add]: a line or an event cut in
/// the middle of a chunk is kept until the rest arrives. It accepts `\n`,
/// `\r\n` and `\r` line ends (a `\r\n` split across two chunks counts once),
/// joins several `data:` lines with `\n`, ignores comment lines such as
/// `: heartbeat`, strips a leading byte order mark and ignores unknown
/// fields.
final class SseParser {
  final _line = StringBuffer();
  final _data = StringBuffer();
  var _eventType = '';
  String? _lastEventId;
  var _atStart = true;
  var _skipLineFeed = false;

  /// The reconnection delay last sent in a `retry:` field, if any.
  Duration? get retry => _retry;
  Duration? _retry;

  /// Parses [chunk] and returns the events it completed, in order.
  List<SseEvent> add(String chunk) {
    final events = <SseEvent>[];
    var text = chunk;
    if (_atStart && text.isNotEmpty) {
      _atStart = false;
      if (text.codeUnitAt(0) == _byteOrderMark) {
        text = text.substring(1);
      }
    }
    var start = 0;
    if (_skipLineFeed && text.isNotEmpty) {
      _skipLineFeed = false;
      if (text.codeUnitAt(0) == _lineFeed) {
        start = 1;
      }
    }
    for (var i = start; i < text.length; i++) {
      final unit = text.codeUnitAt(i);
      if (unit != _lineFeed && unit != _carriageReturn) {
        continue;
      }
      _line.write(text.substring(start, i));
      _processLine(_line.toString(), events);
      _line.clear();
      if (unit == _carriageReturn) {
        if (i + 1 == text.length) {
          _skipLineFeed = true;
        } else if (text.codeUnitAt(i + 1) == _lineFeed) {
          i++;
        }
      }
      start = i + 1;
    }
    _line.write(text.substring(start));
    return events;
  }

  /// Ends the stream: an event not closed by a blank line is dropped, as the
  /// SSE rules require.
  void close() {
    _line.clear();
    _data.clear();
    _eventType = '';
  }

  void _processLine(String line, List<SseEvent> events) {
    if (line.isEmpty) {
      _dispatch(events);
      return;
    }
    if (line.codeUnitAt(0) == _colon) {
      return; // Comment, such as the `: heartbeat` keep-alive.
    }
    final colon = line.indexOf(':');
    final field = colon == -1 ? line : line.substring(0, colon);
    var value = colon == -1 ? '' : line.substring(colon + 1);
    if (value.startsWith(' ')) {
      value = value.substring(1);
    }
    switch (field) {
      case 'event':
        _eventType = value;
      case 'data':
        _data
          ..write(value)
          ..write('\n');
      case 'id' when !value.contains('\u0000'):
        _lastEventId = value;
      case 'retry' when _digits.hasMatch(value):
        _retry = Duration(milliseconds: int.parse(value));
      default:
        break; // Unknown fields are ignored.
    }
  }

  void _dispatch(List<SseEvent> events) {
    if (_data.isEmpty) {
      _eventType = '';
      return;
    }
    final data = _data.toString();
    events.add(
      SseEvent(
        event: _eventType.isEmpty ? SseEvent.defaultEvent : _eventType,
        data: data.substring(0, data.length - 1),
        id: _lastEventId,
      ),
    );
    _data.clear();
    _eventType = '';
  }

  static const _lineFeed = 0x0A;
  static const _carriageReturn = 0x0D;
  static const _colon = 0x3A;
  static const _byteOrderMark = 0xFEFF;
  static final _digits = RegExp(r'^[0-9]+$');
}

/// Turns a stream of text chunks into [SseEvent]s (see [SseParser]).
final class SseDecoder extends StreamTransformerBase<String, SseEvent> {
  /// Creates a decoder. Each stream it binds gets its own parser.
  const SseDecoder();

  /// Decodes a raw response body: UTF-8 (malformed bytes become U+FFFD, as
  /// the SSE rules say) then the event framing. A multi-byte character cut
  /// between two chunks is kept whole.
  static Stream<SseEvent> decodeBytes(Stream<List<int>> bytes) => bytes
      .transform(const Utf8Decoder(allowMalformed: true))
      .transform(const SseDecoder());

  @override
  Stream<SseEvent> bind(Stream<String> stream) =>
      Stream<SseEvent>.eventTransformed(stream, _SseSink.new);
}

final class _SseSink implements EventSink<String> {
  _SseSink(this._out);

  final EventSink<SseEvent> _out;
  final _parser = SseParser();

  @override
  void add(String chunk) => _parser.add(chunk).forEach(_out.add);

  @override
  void addError(Object error, [StackTrace? stackTrace]) =>
      _out.addError(error, stackTrace);

  @override
  void close() {
    _parser.close();
    _out.close();
  }
}
