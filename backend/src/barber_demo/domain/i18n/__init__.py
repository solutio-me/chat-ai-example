"""Detecção de idioma do cliente, pura e sem dependência de framework (ticket #44)."""

from __future__ import annotations

from barber_demo.domain.i18n.language import SupportedLanguage, detect_language

__all__ = ["SupportedLanguage", "detect_language"]
