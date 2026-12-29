import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'ui_language.dart';

/// Options read once from the page URL, such as `?ui=es&picker=off`.
///
/// `ui` picks the starting interface language; `picker=off` hides the
/// language picker, so a recording can keep today's header untouched.
final class UiLanguageOptions {
  /// Creates the options.
  const UiLanguageOptions({
    this.initial = UiLanguage.en,
    this.showPicker = true,
  });

  /// Reads the options from the query of [uri].
  factory UiLanguageOptions.fromUri(Uri uri) {
    final query = uri.queryParameters;
    return UiLanguageOptions(
      initial: UiLanguage.tryParse(query['ui']) ?? UiLanguage.en,
      showPicker: query['picker']?.toLowerCase() != 'off',
    );
  }

  /// The language the interface starts in.
  final UiLanguage initial;

  /// Whether the "Idioma da interface" picker is shown.
  final bool showPicker;
}

/// The URL options of the page. Override it in tests.
final uiLanguageOptionsProvider = Provider<UiLanguageOptions>(
  (ref) => UiLanguageOptions.fromUri(Uri.base),
);

/// The current interface language. Changing it relabels the UI at once and
/// keeps every other state (the conversation, the panel lists).
final uiLanguageProvider = NotifierProvider<UiLanguageController, UiLanguage>(
  UiLanguageController.new,
);

/// Holds the interface language chosen in the picker.
class UiLanguageController extends Notifier<UiLanguage> {
  @override
  UiLanguage build() => ref.read(uiLanguageOptionsProvider).initial;

  /// Switches the interface to [language].
  void select(UiLanguage language) => state = language;
}
