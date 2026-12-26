"""Registro único de ferramentas do agente (ticket G3): schemas, validação e dispatch
para os 4 casos de uso (`get_free_slots`, `book_appointment`, `cancel_appointment`,
`handoff_to_human`), compartilhado pelo loop do agente (G1), pelo servidor MCP (M1,
opcional) e pelos evals (E0).

Nunca deixa uma exceção escapar: todo erro vira `ToolResult(ok=False, ...)` — ver
`registry.ToolRegistry.call`.
"""

from barber_demo.application.tools.context import ToolContext
from barber_demo.application.tools.registry import ToolRegistry
from barber_demo.application.tools.schemas import (
    BOOK_APPOINTMENT,
    CANCEL_APPOINTMENT,
    GET_FREE_SLOTS,
    HANDOFF_TO_HUMAN,
    TOOL_SCHEMAS,
)

__all__ = [
    "BOOK_APPOINTMENT",
    "CANCEL_APPOINTMENT",
    "GET_FREE_SLOTS",
    "HANDOFF_TO_HUMAN",
    "TOOL_SCHEMAS",
    "ToolContext",
    "ToolRegistry",
]
