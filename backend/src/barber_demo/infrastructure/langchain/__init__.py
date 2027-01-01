"""Adaptador do port `LlmClient` (L2, #61) sobre LangChain (`langchain-anthropic`)."""

from __future__ import annotations

from barber_demo.infrastructure.langchain.client import LangChainLlmClient

__all__ = ["LangChainLlmClient"]
