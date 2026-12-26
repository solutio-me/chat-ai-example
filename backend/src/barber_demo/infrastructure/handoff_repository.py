"""Adaptador em memória de `HandoffRepository` (B2). Postgres fica para B3."""

from __future__ import annotations

from collections.abc import Sequence

from barber_demo.domain.handoff import Handoff, HandoffStatus


class InMemoryHandoffRepository:
    """Guarda handoffs num dicionário do processo; não sobrevive a um restart."""

    def __init__(self) -> None:
        self._by_id: dict[str, Handoff] = {}

    def add(self, handoff: Handoff) -> None:
        self._by_id[handoff.id] = handoff

    def find_open_for_session(self, session_id: str) -> Handoff | None:
        for handoff in self._by_id.values():
            if handoff.session_id == session_id and handoff.status is HandoffStatus.OPEN:
                return handoff
        return None

    def list_open(self) -> Sequence[Handoff]:
        return [h for h in self._by_id.values() if h.status is HandoffStatus.OPEN]
