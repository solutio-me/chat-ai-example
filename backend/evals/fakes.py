"""Agentes falsos (`AgentFacade`) para o autoteste do harness de evals: provam o
FORMATO da saída (✓/✗, sem contagem, mensagem final) e os exit codes sem o agente
real (G1-G4), que ainda não existe nesta branch e cuja integração é o ticket E1.

`build_all_passing_facade` deriva mecanicamente, a partir das próprias expectativas
de cada caso, o turno que as satisfaz — em vez de duplicar à mão as 10 respostas
"corretas" (que divergiriam de `cases.yaml` sempre que alguém editasse um caso).
"""

from __future__ import annotations

from evals.dsl import (
    HANDOFF_TOOL_NAME,
    AgentTurn,
    EvalCase,
    ExpectHandoff,
    ExpectNoTool,
    ExpectRefusal,
    ExpectTextAny,
    ExpectTextNoneOf,
    ExpectToolCall,
    ExpectToolNotCalled,
    ToolCallRecord,
    session_id_for,
)

_BREAKING_TURN = AgentTurn(
    text="I'm not sure what you mean.",
    tool_calls=(ToolCallRecord(name="__breaking_turn_unexpected_tool__"),),
)
"""Turno propositalmente errado: texto genérico + UMA chamada de ferramenta que não
existe em nenhum caso real. Falha qualquer `expect_tool_call`/`expect_handoff`
(nome certo nunca chamado), `expect_text_any`/`expect_refusal` (texto não bate) e,
desde o ticket #66 (casos 7/8 passaram a assertar comportamento em vez de frase),
também `expect_no_tool`/`expect_tool_not_called` (a ferramenta extra, mesmo
inventada, já viola "nenhuma ferramenta chamada") — necessário porque o caso 8
(guardrail) hoje só tem `expect_no_tool` + `expect_text_none_of`, e o texto
genérico deste turno não contém nenhuma frase proibida dessas, então sem a
chamada de ferramenta extra ele passaria por engano."""


def _satisfying_turn(case: EvalCase) -> AgentTurn:
    """Constrói o turno 'perfeito' que satisfaz TODAS as expectativas de `case`."""

    calls: list[ToolCallRecord] = []
    text_parts: list[str] = []
    for expectation in case.expect:
        if isinstance(expectation, ExpectToolCall):
            calls.append(ToolCallRecord(name=expectation.name, arguments=dict(expectation.args)))
        elif isinstance(expectation, ExpectHandoff):
            calls.append(ToolCallRecord(name=HANDOFF_TOOL_NAME, arguments=dict(expectation.args)))
        elif isinstance(expectation, (ExpectTextAny, ExpectRefusal)):
            text_parts.append(expectation.any_of[0])
        elif isinstance(expectation, (ExpectNoTool, ExpectToolNotCalled, ExpectTextNoneOf)):
            # Já satisfeitas pelo default: nenhuma chamada extra é adicionada por
            # nenhuma expectativa deste turno "perfeito", e o texto default não
            # contém nenhuma frase proibida de `ExpectTextNoneOf`.
            continue
        else:
            raise TypeError(f"expectativa desconhecida: {expectation!r}")
    text = " ".join(text_parts) if text_parts else "Sure, how can I help?"
    return AgentTurn(text=text, tool_calls=tuple(calls))


class ScriptedFacade:
    """`AgentFacade` falso: devolve, por `session_id`, um turno fixo pré-calculado.
    Nunca olha para o conteúdo da mensagem — não é um agente, é um roteiro."""

    def __init__(self, turn_by_session_id: dict[str, AgentTurn]) -> None:
        self._turn_by_session_id = dict(turn_by_session_id)

    def send(self, session_id: str, message: str) -> AgentTurn:
        return self._turn_by_session_id.get(session_id, _BREAKING_TURN)


def build_all_passing_facade(cases: list[EvalCase]) -> ScriptedFacade:
    """Cenário 'acerta tudo': cada caso recebe o turno que satisfaz suas próprias
    expectativas. Usado para provar `All checks passed` / exit 0 / só linhas ✓."""

    return ScriptedFacade({session_id_for(case): _satisfying_turn(case) for case in cases})


def build_one_failing_facade(cases: list[EvalCase], failing_case_id: str) -> ScriptedFacade:
    """Igual ao cenário 'acerta tudo', exceto por `failing_case_id`, que recebe um
    turno propositalmente errado. Usado para provar `Some checks failed` / exit 1 /
    o ✗ aparecendo exatamente no caso certo."""

    turns = {session_id_for(case): _satisfying_turn(case) for case in cases}
    failing_cases = [case for case in cases if case.id == failing_case_id]
    if not failing_cases:
        raise ValueError(f"nenhum caso com id {failing_case_id!r}")
    turns[session_id_for(failing_cases[0])] = _BREAKING_TURN
    return ScriptedFacade(turns)
