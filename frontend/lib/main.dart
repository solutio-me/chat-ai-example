import 'package:flutter/foundation.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'app/app.dart';
import 'app/providers.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  if (kIsWeb) {
    // Flutter web paints on a canvas: turning semantics on builds the DOM tree
    // the QA reads and clicks in the browser (flt-semantics-identifier).
    SemanticsBinding.instance.ensureSemantics();
  }
  runApp(ProviderScope(overrides: appOverrides, child: const BarberHouseApp()));
}
