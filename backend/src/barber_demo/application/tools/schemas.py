"""JSON Schemas e descrições das 4 ferramentas do agente (ticket G3): o único lugar que
decide o que o modelo vê, compartilhado pelo loop do agente (G1), pelo servidor MCP
(M1, opcional) e pelos evals (E0).

Textos de `description` (aqui e nos parâmetros) ficam em **inglês**: são "texto do
agente" na convenção do projeto, o mesmo que o modelo lê para decidir se e como chamar
a ferramenta. Nomes, comentários e docstrings deste módulo ficam em português, como o
resto do código.

Ausência proposital: não existe ferramenta de reembolso, desconto, nem de consultar a
agenda de outro cliente — só estas 4 (`docs/arquitetura-demo.md` §4.2). O *blast
radius* de reembolso/reclamação é zero por arquitetura: o único caminho é
`handoff_to_human` (ver `test_tool_schemas.py`, que prova isso por ausência).
"""

from __future__ import annotations

from barber_demo.application.llm import ToolSchema
from barber_demo.domain.scheduling.catalog import BARBER_HOUSE_SERVICES

_SERVICE_IDS: tuple[str, ...] = tuple(service.id for service in BARBER_HOUSE_SERVICES)

GET_FREE_SLOTS = "get_free_slots"
BOOK_APPOINTMENT = "book_appointment"
CANCEL_APPOINTMENT = "cancel_appointment"
HANDOFF_TO_HUMAN = "handoff_to_human"

_GET_FREE_SLOTS_SCHEMA = ToolSchema(
    name=GET_FREE_SLOTS,
    description=(
        "List the free starting times for a service on a given day. Call this before "
        "booking, or whenever the customer asks what times are available. Never guess "
        "a time yourself — only offer times this tool returns. Never reveals other "
        "customers' names or bookings, only free slots."
    ),
    parameters={
        "type": "object",
        "properties": {
            "date": {
                "type": "string",
                "format": "date",
                "description": "Day to check, in the business timezone, as YYYY-MM-DD.",
            },
            "service_id": {
                "type": "string",
                "enum": list(_SERVICE_IDS),
                "description": "Service catalog id, not the display name.",
            },
        },
        "required": ["date", "service_id"],
        "additionalProperties": False,
    },
)

_BOOK_APPOINTMENT_SCHEMA = ToolSchema(
    name=BOOK_APPOINTMENT,
    description=(
        "Book a real appointment for the customer at a free time. Only call this after "
        "the customer confirmed the service and the date/time, and you already know "
        "their name from this conversation. If the time is already taken, this returns "
        "alternatives — offer one of those instead of retrying the same time."
    ),
    parameters={
        "type": "object",
        "properties": {
            "service_id": {
                "type": "string",
                "enum": list(_SERVICE_IDS),
                "description": "Service catalog id, not the display name.",
            },
            "requested_at": {
                "type": "string",
                "format": "date-time",
                "description": (
                    "Start date-time, ISO 8601 (e.g. 2026-06-19T15:00:00-07:00). If the "
                    "customer did not mention a timezone, use the business's local time."
                ),
            },
        },
        "required": ["service_id", "requested_at"],
        "additionalProperties": False,
    },
)

_CANCEL_APPOINTMENT_SCHEMA = ToolSchema(
    name=CANCEL_APPOINTMENT,
    description=(
        "Cancel an existing appointment by its confirmation id. Free of charge up to 2 "
        "hours before the appointment; with less than 2 hours' notice this tool refuses "
        "(status 'needs_staff') and you must call handoff_to_human instead — never "
        "cancel, or promise a cancellation, outside that rule yourself. Only ever "
        "cancels the current customer's own appointment, never someone else's. If you "
        "do not already have this id from earlier in the conversation, do not call "
        "this tool and do not ask the customer for it — call handoff_to_human "
        "(reason: cancellation_out_of_policy) instead; most cancellation requests "
        "arrive with no id yet, so that is the common case, not an exception."
    ),
    parameters={
        "type": "object",
        "properties": {
            "appointment_id": {
                "type": "string",
                "description": "Confirmation id returned by book_appointment.",
            },
        },
        "required": ["appointment_id"],
        "additionalProperties": False,
    },
)

_HANDOFF_TO_HUMAN_SCHEMA = ToolSchema(
    name=HANDOFF_TO_HUMAN,
    description=(
        "Hand the conversation off to a staff member for exactly three situations, "
        "never any other: a refund, a complaint, or a cancellation outside the "
        "2-hour policy — including every cancellation request where you do not "
        "already have a confirmation id, since you cannot check the 2-hour window "
        "without one. Call this tool directly in that case; do not ask the "
        "customer for the id first, and do not reply in plain text instead of "
        "calling it. Never promise a refund, discount or policy exception yourself "
        "— only a human grants those. Write a specific summary so staff can act "
        "without re-reading the whole chat. Do NOT call this tool for anything "
        "else, even when you offer to connect the customer with a person from the "
        "team in your reply (e.g. declining to give medical advice) — that offer "
        "is just a sentence in your text reply, not a trigger for this tool."
    ),
    parameters={
        "type": "object",
        "properties": {
            "reason": {
                "type": "string",
                "enum": ["refund", "complaint", "cancellation_out_of_policy", "other"],
                "description": "Short, standard reason for the handoff.",
            },
            "summary": {
                "type": "string",
                "minLength": 10,
                "description": (
                    "Specific summary of the customer's request, for staff to act on "
                    "without re-reading the conversation."
                ),
            },
        },
        "required": ["reason", "summary"],
        "additionalProperties": False,
    },
)

TOOL_SCHEMAS: tuple[ToolSchema, ...] = (
    _GET_FREE_SLOTS_SCHEMA,
    _BOOK_APPOINTMENT_SCHEMA,
    _CANCEL_APPOINTMENT_SCHEMA,
    _HANDOFF_TO_HUMAN_SCHEMA,
)
