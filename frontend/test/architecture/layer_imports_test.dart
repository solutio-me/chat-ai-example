import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// The layers depend inward only: `app -> features -> core`.
void main() {
  final importLine = RegExp(r'''^\s*(?:import|export)\s+['"]([^'"]+)['"]''');

  Iterable<(String, String)> importsUnder(String dir) sync* {
    final files = Directory(dir)
        .listSync(recursive: true)
        .whereType<File>()
        .where((f) => f.path.endsWith('.dart'));
    for (final file in files) {
      for (final line in file.readAsLinesSync()) {
        if (importLine.firstMatch(line) case final match?) {
          yield (file.path, match.group(1)!);
        }
      }
    }
  }

  bool reaches(String uri, String layer) =>
      uri.startsWith('package:barber_house_demo/$layer/') ||
      RegExp('(^|/)$layer/').hasMatch(uri) && !uri.startsWith('package:');

  test('no file under lib/features imports lib/app', () {
    final offenders = [
      for (final (file, uri) in importsUnder('lib/features'))
        if (reaches(uri, 'app')) '$file -> $uri',
    ];
    expect(offenders, isEmpty);
  });

  test('no file under lib/core imports lib/app or lib/features', () {
    final offenders = [
      for (final (file, uri) in importsUnder('lib/core'))
        if (reaches(uri, 'app') || reaches(uri, 'features')) '$file -> $uri',
    ];
    expect(offenders, isEmpty);
  });
}
