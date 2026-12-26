"""Exceções do domínio: violações de invariante dos tipos puros de `domain`."""

from __future__ import annotations


class DomainError(Exception):
    """Base de toda exceção levantada por uma entidade ou value object do domínio."""


class InvalidServiceError(DomainError):
    """`Service` com preço ou duração que não descreve um serviço real."""


class InvalidSlotError(DomainError):
    """`Slot` cujo intervalo de tempo é vazio ou invertido."""


class InvalidAppointmentError(DomainError):
    """`Appointment` com dados estruturalmente inconsistentes."""


class InvalidHandoffError(DomainError):
    """`Handoff` sem motivo ou resumo utilizável pela equipe."""


class InvalidKbChunkError(DomainError):
    """`KbChunk` sem texto ou com embedding de forma inválida (vazio, não numérico, não finito)."""


class InvalidRetrievalResultError(DomainError):
    """`RetrievalResult` com `score` que não é um número finito."""
