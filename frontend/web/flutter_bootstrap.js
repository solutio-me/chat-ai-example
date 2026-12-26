{{flutter_js}}
{{flutter_build_config}}

_flutter.loader.load({
  config: {
    // The demo must run offline. Fonts ship with the app (Inter, Material
    // icons); a missing glyph must never trigger a request to
    // fonts.gstatic.com, so fallback fonts resolve to this server instead.
    fontFallbackBaseUrl: "assets/fallback-fonts/",
  },
});
