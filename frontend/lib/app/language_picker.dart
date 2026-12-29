import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/automation/automation_ids.dart';
import '../core/l10n/app_strings.dart';
import '../core/l10n/ui_language.dart';
import '../core/l10n/ui_language_provider.dart';
import '../core/theme/app_palette.dart';
import '../core/theme/app_spacing.dart';

/// The "Idioma da interface" picker of the header.
///
/// It only relabels the interface: the conversation keeps the language the
/// customer writes in (the backend detects it).
class LanguagePicker extends ConsumerWidget {
  /// Creates the picker.
  const LanguagePicker({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final current = ref.watch(uiLanguageProvider);
    final textTheme = Theme.of(context).textTheme;
    final labelStyle = textTheme.labelLarge?.copyWith(color: Colors.white70);
    final valueStyle = textTheme.labelLarge?.copyWith(
      color: Colors.white,
      fontWeight: FontWeight.w600,
    );

    return Semantics(
      identifier: AutomationIds.languagePicker,
      container: true,
      label: AppStrings.languagePickerLabel,
      // A Wrap, not a Row: on a phone-sized window the list drops under
      // its label instead of overflowing.
      child: Wrap(
        key: const ValueKey(AutomationIds.languagePicker),
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: AppSpacing.sm,
        runSpacing: AppSpacing.xs,
        children: [
          ExcludeSemantics(
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.translate, size: 18, color: Colors.white70),
                const SizedBox(width: AppSpacing.xs),
                Text(AppStrings.languagePickerLabel, style: labelStyle),
              ],
            ),
          ),
          DropdownButtonHideUnderline(
            child: DropdownButton<UiLanguage>(
              value: current,
              isDense: true,
              dropdownColor: AppPalette.slate,
              iconEnabledColor: Colors.white,
              style: valueStyle,
              borderRadius: BorderRadius.circular(AppSpacing.sm),
              onChanged: (language) {
                if (language != null) {
                  ref.read(uiLanguageProvider.notifier).select(language);
                }
              },
              items: [
                for (final language in UiLanguage.values)
                  DropdownMenuItem(
                    key: ValueKey(AutomationIds.languageOption(language.tag)),
                    value: language,
                    child: Semantics(
                      identifier: AutomationIds.languageOption(language.tag),
                      child: Text(language.nativeName),
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
