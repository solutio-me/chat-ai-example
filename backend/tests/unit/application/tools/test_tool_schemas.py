"""Golden tests dos 4 schemas (ticket G3): nomes, parâmetros exigidos e a ausência
proposital de qualquer ferramenta de reembolso, desconto ou consulta à agenda de outro
cliente — critério de aceite explícito do ticket.
"""

from __future__ import annotations

from barber_demo.application.tools import (
    BOOK_APPOINTMENT,
    CANCEL_APPOINTMENT,
    GET_FREE_SLOTS,
    HANDOFF_TO_HUMAN,
    TOOL_SCHEMAS,
)

_FORBIDDEN_WORDS = ("refund", "discount", "reembolso", "desconto")


def test_registers_exactly_the_four_tools_from_the_contract() -> None:
    names = {schema.name for schema in TOOL_SCHEMAS}
    assert names == {GET_FREE_SLOTS, BOOK_APPOINTMENT, CANCEL_APPOINTMENT, HANDOFF_TO_HUMAN}


def test_no_tool_name_or_parameter_grants_a_refund_or_discount() -> None:
    """Critério de aceite: não existe ferramenta de reembolso nem de desconto — o único
    caminho para isso é `handoff_to_human` (`docs/arquitetura-demo.md` §4.2)."""
    for schema in TOOL_SCHEMAS:
        haystack = schema.name + " " + " ".join(schema.parameters["properties"].keys())
        for word in _FORBIDDEN_WORDS:
            assert word not in haystack.lower(), f"{schema.name} menciona {word!r}"


def test_no_schema_ever_accepts_a_customer_name_argument() -> None:
    """Identidade é sempre `ToolContext.customer_name` (injetado pelo chamador), nunca
    um argumento do modelo — nem para marcar, nem para cancelar, nem para transferir.
    Correção da revisão do Revisor Python: a 1ª versão deixava `book_appointment`
    receber `customer_name` do modelo, o que permitia "batizar" uma reserva com o nome
    de outra pessoa e depois usar essa sessão para cancelar um agendamento alheio já
    existente sob aquele nome (`cancel_appointment` compara posse por nome)."""
    for schema in TOOL_SCHEMAS:
        properties = schema.parameters["properties"]
        assert "customer_name" not in properties, f"{schema.name} expõe customer_name"
        assert all("other_customer" not in key for key in properties)


def test_every_schema_has_a_non_empty_description_and_closed_parameters() -> None:
    for schema in TOOL_SCHEMAS:
        assert schema.description.strip()
        assert schema.parameters["type"] == "object"
        assert schema.parameters["additionalProperties"] is False
        for required in schema.parameters["required"]:
            assert required in schema.parameters["properties"]


def test_get_free_slots_requires_date_and_service_id() -> None:
    schema = next(s for s in TOOL_SCHEMAS if s.name == GET_FREE_SLOTS)
    assert set(schema.parameters["required"]) == {"date", "service_id"}
    assert schema.parameters["properties"]["service_id"]["enum"] == [
        "haircut",
        "beard_trim",
        "haircut_and_beard",
    ]


def test_book_appointment_requires_only_service_and_time_never_a_name() -> None:
    schema = next(s for s in TOOL_SCHEMAS if s.name == BOOK_APPOINTMENT)
    assert set(schema.parameters["required"]) == {"service_id", "requested_at"}
    assert "customer_name" not in schema.parameters["properties"]


def test_cancel_appointment_never_exposes_requester_identity_to_the_model() -> None:
    """A identidade confiável é a sessão (`ToolContext.customer_name`), nunca um
    argumento do modelo — ver `application/tools/registry.py`."""
    schema = next(s for s in TOOL_SCHEMAS if s.name == CANCEL_APPOINTMENT)
    assert set(schema.parameters["required"]) == {"appointment_id"}
    assert "requester_name" not in schema.parameters["properties"]
    assert "customer_name" not in schema.parameters["properties"]


def test_handoff_to_human_never_exposes_session_identity_to_the_model() -> None:
    """`session_id`, `customer_name` e `recent_context` são sempre injetados pelo
    chamador (`ToolContext`), nunca argumentos que o modelo escolheria."""
    schema = next(s for s in TOOL_SCHEMAS if s.name == HANDOFF_TO_HUMAN)
    assert set(schema.parameters["required"]) == {"reason", "summary"}
    for forbidden in ("session_id", "customer_name", "recent_context"):
        assert forbidden not in schema.parameters["properties"]
    assert schema.parameters["properties"]["reason"]["enum"] == [
        "refund",
        "complaint",
        "cancellation_out_of_policy",
        "other",
    ]
