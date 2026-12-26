"""Adaptador real do port `LlmClient` (G2, #21) sobre o SDK da Anthropic."""

from __future__ import annotations

from barber_demo.infrastructure.anthropic.client import AnthropicLlmClient

__all__ = ["AnthropicLlmClient"]
