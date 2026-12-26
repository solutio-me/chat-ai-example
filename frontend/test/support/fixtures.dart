import 'dart:convert';
import 'dart:io';

import 'package:barber_house_demo/features/chat/data/chat_event_json.dart';
import 'package:barber_house_demo/features/chat/domain/chat_event.dart';

/// Root of the golden fixtures of the frozen contract (`flutter test` runs
/// from `frontend/`).
final fixturesDir = Directory('../contracts/fixtures');

/// Decoded JSON of a fixture file, path relative to [fixturesDir].
Object? readFixtureJson(String path) =>
    jsonDecode(File('${fixturesDir.path}/$path').readAsStringSync());

/// The canonical events of a `*.events.json` fixture as [ChatEvent]s.
List<ChatEvent> readFixtureEvents(String path) => [
  for (final entry in readFixtureJson(path)! as List<Object?>)
    switch (entry) {
      {'event': final String event, 'data': final Object? data} =>
        ChatEventJson.fromSse(event, data),
      _ => throw FormatException('Bad fixture entry in $path: $entry'),
    },
];

/// The chat turns of the section 3 flow, in order: (`NN_name`, message).
List<(String, String)> fixtureChatTurns() {
  final requests =
      Directory('${fixturesDir.path}/chat')
          .listSync()
          .whereType<File>()
          .map((f) => f.uri.pathSegments.last)
          .where((name) => name.endsWith('.request.json'))
          .toList()
        ..sort();
  return [
    for (final name in requests)
      (
        name.replaceFirst('.request.json', ''),
        switch (readFixtureJson('chat/$name')) {
          {'message': final String message} => message,
          final other => throw FormatException('Bad request $name: $other'),
        },
      ),
  ];
}
