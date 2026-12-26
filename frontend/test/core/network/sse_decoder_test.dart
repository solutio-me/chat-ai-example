import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:barber_house_demo/core/network/sse_decoder.dart';
import 'package:barber_house_demo/core/network/sse_event.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../support/fixtures.dart';

/// Decodes [bytes] cut into chunks at [cuts] (sorted byte offsets).
Future<List<SseEvent>> decodeCut(List<int> bytes, List<int> cuts) {
  final chunks = <List<int>>[];
  var start = 0;
  for (final cut in [...cuts, bytes.length]) {
    chunks.add(bytes.sublist(start, cut));
    start = cut;
  }
  return SseDecoder.decodeBytes(Stream.fromIterable(chunks)).toList();
}

/// `(event, decoded data)` of each event, the shape of `*.events.json`.
List<Map<String, Object?>> asFixtureEntries(List<SseEvent> events) => [
  for (final e in events) {'event': e.event, 'data': jsonDecode(e.data)},
];

Future<List<SseEvent>> decodeText(List<String> chunks) =>
    Stream.fromIterable(chunks).transform(const SseDecoder()).toList();

void main() {
  /// Every `.sse` fixture that has a canonical `.events.json` next to it.
  final sseFiles =
      fixturesDir
          .listSync(recursive: true)
          .whereType<File>()
          .where((f) => f.path.endsWith('.sse'))
          .toList()
        ..sort((a, b) => a.path.compareTo(b.path));
  final goldenPairs = [
    for (final file in sseFiles)
      if (File(file.path.replaceFirst('.sse', '.events.json')).existsSync())
        file.path.substring(fixturesDir.path.length + 1),
  ];

  test('covers the chat flow and the framing edge cases', () {
    expect(
      goldenPairs,
      containsAll(<String>[
        'chat/01_hours_and_price.sse',
        'chat/03_book.sse',
        'chat/04_refund_handoff.sse',
        'sse/framing_edgecases.sse',
      ]),
    );
  });

  group('golden fixtures', () {
    for (final path in goldenPairs) {
      final bytes = File('${fixturesDir.path}/$path').readAsBytesSync();
      final expected = readFixtureJson(
        path.replaceFirst('.sse', '.events.json'),
      );

      test('$path in one chunk', () async {
        expect(asFixtureEntries(await decodeCut(bytes, [])), expected);
      });

      test('$path one byte at a time', () async {
        final cuts = [for (var i = 1; i < bytes.length; i++) i];
        expect(asFixtureEntries(await decodeCut(bytes, cuts)), expected);
      });

      test('$path cut in two at every offset', () async {
        for (var cut = 1; cut < bytes.length; cut++) {
          expect(
            asFixtureEntries(await decodeCut(bytes, [cut])),
            expected,
            reason: 'cut at byte $cut',
          );
        }
      });

      test('$path cut at random offsets', () async {
        for (var seed = 0; seed < 200; seed++) {
          final random = Random(seed);
          final cuts = <int>{
            for (var i = random.nextInt(12); i > 0; i--)
              1 + random.nextInt(bytes.length - 1),
          }.toList()..sort();
          expect(
            asFixtureEntries(await decodeCut(bytes, cuts)),
            expected,
            reason: 'seed $seed, cuts $cuts',
          );
        }
      });
    }

    test(
      'the edge-case fixture really uses CRLF, heartbeats and data lines',
      () {
        final text = File('${fixturesDir.path}/sse/framing_edgecases.sse')
            .readAsStringSync();
        expect(text, contains('\r\n'));
        expect(text, contains(': heartbeat'));
        expect(RegExp(r'^data:', multiLine: true).allMatches(text).length, 3);
      },
    );

    test('the panel stream keeps the cards and drops the heartbeats', () async {
      final bytes = File('${fixturesDir.path}/panel/events.sse')
          .readAsBytesSync();
      final events = await decodeCut(bytes, [7, 50, 51, 300]);
      expect(events.map((e) => e.event), ['appointment', 'handoff']);
    });

    test('the upstream error stream ends with its error event', () async {
      final bytes = File('${fixturesDir.path}/errors/chat_upstream_error.sse')
          .readAsBytesSync();
      expect(asFixtureEntries(await decodeCut(bytes, [3, 20])), [
        {'event': 'typing', 'data': <String, Object?>{}},
        {
          'event': 'error',
          'data': {
            'code': 'upstream_error',
            'message': 'Something went wrong. Please try again.',
          },
        },
      ]);
    });
  });

  group('framing rules', () {
    test('joins data lines with a line feed', () async {
      expect(await decodeText(['data: a\ndata: b\ndata:\n\n']), [
        const SseEvent(data: 'a\nb\n'),
      ]);
    });

    test('accepts LF, CRLF and lone CR line ends', () async {
      final expected = [
        const SseEvent(event: 'x', data: '1'),
        const SseEvent(event: 'y', data: '2'),
      ];
      expect(
        await decodeText(['event: x\ndata: 1\n\nevent: y\ndata: 2\n\n']),
        expected,
      );
      expect(
        await decodeText([
          'event: x\r\ndata: 1\r\n\r\nevent: y\r\ndata: 2\r\n\r\n',
        ]),
        expected,
      );
      expect(
        await decodeText(['event: x\rdata: 1\r\revent: y\rdata: 2\r\r']),
        expected,
      );
    });

    test('a CRLF split between two chunks is one line end', () async {
      // A phantom blank line between "a" and "b" would dispatch "a" alone.
      expect(await decodeText(['data: a\r', '\ndata: b\r', '\n\r', '\n']), [
        const SseEvent(data: 'a\nb'),
      ]);
    });

    test('ignores comments, unknown fields and events without data', () async {
      expect(
        await decodeText([
          ': heartbeat\n\n',
          ':keep-alive\n',
          'event: lonely\n\n',
          'foo: bar\n',
          'event: token\n',
          'data: {}\n\n',
        ]),
        [const SseEvent(event: 'token', data: '{}')],
      );
    });

    test('removes only one space after the colon', () async {
      expect(await decodeText(['data:no-space\n\n', 'data:   three\n\n']), [
        const SseEvent(data: 'no-space'),
        const SseEvent(data: '  three'),
      ]);
    });

    test('a line without colon is a field with an empty value', () async {
      expect(await decodeText(['data\n\n']), [const SseEvent(data: '')]);
    });

    test('the event name resets after each event', () async {
      expect(await decodeText(['event: token\ndata: 1\n\ndata: 2\n\n']), [
        const SseEvent(event: 'token', data: '1'),
        const SseEvent(data: '2'),
      ]);
    });

    test('keeps the last event id and reads retry', () async {
      final parser = SseParser();
      final events = [
        ...parser.add('id: 7\ndata: a\n\n'),
        ...parser.add('retry: 2500\ndata: b\n\n'),
        ...parser.add('retry: soon\nid: bad\u0000\ndata: c\n\n'),
      ];
      expect(events.map((e) => e.id), ['7', '7', '7']);
      expect(parser.retry, const Duration(milliseconds: 2500));
    });

    test('strips a leading byte order mark', () async {
      expect(await decodeText(['\uFEFF', 'event: token\ndata: 1\n\n']), [
        const SseEvent(event: 'token', data: '1'),
      ]);
    });

    test('drops an event cut off by the end of the stream', () async {
      expect(await decodeText(['data: complete\n\n', 'data: partial\n']), [
        const SseEvent(data: 'complete'),
      ]);
    });

    test('keeps a multi-byte character cut between two chunks', () async {
      final bytes = utf8.encode('data: {"text": "café — ok"}\n\n');
      final cut = utf8.encode('data: {"text": "caf').length + 1;
      final events = await decodeCut(bytes, [cut]);
      expect(jsonDecode(events.single.data), {'text': 'café — ok'});
    });

    test('turns malformed UTF-8 into the replacement character', () async {
      final events = await decodeCut([
        ...utf8.encode('data: a'),
        0xFF,
        ...utf8.encode('b\n\n'),
      ], []);
      expect(events.single.data, 'a\uFFFDb');
    });
  });
}
