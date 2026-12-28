import 'package:flutter/painting.dart';

/// The bit of Markdown the agent writes in its replies: `**bold**`.
///
/// The model sometimes stresses an hour or a price with `**`; shown raw, the
/// asterisks read as noise in the video. Only bold is supported: anything
/// else stays as plain text.
abstract final class InlineMarkdown {
  static const _marker = '**';

  /// [text] split into plain and bold runs, without the markers.
  ///
  /// A marker still waiting for its closing pair (a reply mid-stream) is
  /// dropped and the rest is shown bold, so the asterisks never flash on
  /// screen while the tokens arrive.
  static List<TextSpan> spans(String text, {required TextStyle bold}) {
    final parts = text.split(_marker);
    return [
      for (var i = 0; i < parts.length; i++)
        if (parts[i].isNotEmpty)
          TextSpan(text: parts[i], style: i.isOdd ? bold : null),
    ];
  }

  /// [text] without the markers, for the semantics label.
  static String plain(String text) => text.replaceAll(_marker, '');
}
