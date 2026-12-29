/// The languages of the interface text (labels, buttons, captions).
///
/// Independent of the conversation language: the backend answers in the
/// language the customer writes in, whatever the interface shows.
enum UiLanguage {
  /// English, the default (the recording language).
  en('en', 'English'),

  /// Brazilian Portuguese.
  ptBr('pt-BR', 'Português (Brasil)'),

  /// Spanish.
  es('es', 'Español');

  const UiLanguage(this.tag, this.nativeName);

  /// BCP 47 tag, also accepted by the `ui` URL parameter (`?ui=pt-BR`).
  final String tag;

  /// Name of the language written in that language, for the picker.
  final String nativeName;

  /// The language of [tag] (case-insensitive, `pt` and `pt_BR` accepted),
  /// or `null` when [tag] names none of them.
  static UiLanguage? tryParse(String? tag) {
    final normalized = tag?.trim().toLowerCase().replaceAll('_', '-');
    return switch (normalized) {
      'en' || 'en-us' => en,
      'pt' || 'pt-br' => ptBr,
      'es' => es,
      _ => null,
    };
  }
}
