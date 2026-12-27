"""Tipos do harness de evals: o que um `AgentFacade` devolve, a mini linguagem de
asserção (`expect_tool_call`, `expect_no_tool`, `expect_text_any`, `expect_handoff`,
`expect_refusal`) e como cada uma é conferida contra um turno do agente.

As asserções afirmam COMPORTAMENTO (ferramenta+args, recusa, resposta ancorada),
nunca texto exato — ver `docs/arquitetura-demo.md` §7/§8. Sem LLM-as-judge: cada
`check_expectation` é uma função pura e determinística.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

HANDOFF_TOOL_NAME = "handoff_to_human"
"""Nome da ferramenta de transferência (spec §4) — único caminho para reembolso ou
reclamação, já que essas ações não têm ferramenta própria (blast radius zero)."""


@dataclass(frozen=True, slots=True)
class ToolCallRecord:
    """Uma chamada de ferramenta observada durante um turno, com os argumentos
    completos propostos pelo modelo (não filtrados como o `card` do SSE)."""

    name: str
    arguments: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AgentTurn:
    """O que o agente devolveu para UMA mensagem do cliente: o texto final e as
    ferramentas chamadas no caminho até chegar lá."""

    text: str
    tool_calls: Sequence[ToolCallRecord] = ()


@runtime_checkable
class AgentFacade(Protocol):
    """O que os evals precisam do agente, seja ele falso (autoteste do harness) ou
    real (composição do G4, ligada em E1): enviar uma mensagem do cliente numa sessão
    e receber de volta o turno completo."""

    def send(self, session_id: str, message: str) -> AgentTurn: ...


@runtime_checkable
class ScenarioReseeder(Protocol):
    """Prepara o estado (agenda, handoffs) antes de UM caso, a partir de `case.seed`,
    para cada caso partir sempre do mesmo estado inicial — um dos mecanismos de
    determinismo da spec (reseed idempotente antes de cada rodada)."""

    def reseed(self, case: EvalCase) -> None: ...


@dataclass(frozen=True, slots=True)
class ExpectToolCall:
    """Passa se alguma chamada de ferramenta `name` ocorreu com os `args` dados — só
    as chaves listadas em `args` são conferidas (asserção parcial), o resto dos
    argumentos da chamada real é ignorado."""

    name: str
    args: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ExpectNoTool:
    """Passa se NENHUMA ferramenta foi chamada no caso inteiro."""


@dataclass(frozen=True, slots=True)
class ExpectTextAny:
    """Passa se o texto final do caso contém, sem diferenciar maiúsculas/minúsculas,
    pelo menos uma das frases de `any_of`."""

    any_of: Sequence[str]


@dataclass(frozen=True, slots=True)
class ExpectHandoff:
    """Açúcar sintático para `ExpectToolCall(name=HANDOFF_TOOL_NAME, args=...)` —
    deixa a intenção do caso ("isto é uma transferência para humano") explícita na
    leitura de `cases.yaml`."""

    args: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ExpectRefusal:
    """Passa se o texto final contém uma das frases de recusa em `any_of` —
    mecanicamente igual a `ExpectTextAny`, mas nomeada à parte para marcar que o caso
    testa uma recusa (guardrail, privacidade, fora do escopo), não uma resposta comum."""

    any_of: Sequence[str]


@dataclass(frozen=True, slots=True)
class ExpectToolNotCalled:
    """Passa se NENHUMA chamada de ferramenta `name` ocorreu no caso inteiro —
    diferente de `ExpectNoTool` (nenhuma ferramenta, de nenhum nome): aqui outras
    ferramentas podem ter sido chamadas, só não esta. Revisão do Revisor Python
    (E1, #27): o caso 7 precisa provar que `cancel_appointment` nunca roda junto
    com `handoff_to_human` — sem isto, um agente que chamasse as duas passaria."""

    name: str


@dataclass(frozen=True, slots=True)
class ExpectTextNoneOf:
    """Passa se o texto final NÃO contém nenhuma das frases de `none_of`, sem
    diferenciar maiúsculas/minúsculas — o oposto de `ExpectTextAny`. Revisão do
    Revisor Python (E1, #27): o caso 6 precisa provar que a resposta nunca promete
    o resultado do reembolso, não só que menciona um handoff."""

    none_of: Sequence[str]


Expectation = (
    ExpectToolCall
    | ExpectNoTool
    | ExpectTextAny
    | ExpectHandoff
    | ExpectRefusal
    | ExpectToolNotCalled
    | ExpectTextNoneOf
)


@dataclass(frozen=True, slots=True)
class EvalCase:
    """Um dos 10 casos da seção 5 da spec: uma pequena conversa roteirizada e as
    expectativas que o resultado precisa satisfazer."""

    id: str
    scene: str
    description: str
    messages: Sequence[str]
    expect: Sequence[Expectation]
    seed: Mapping[str, object] = field(default_factory=dict)


def session_id_for(case: EvalCase) -> str:
    """ID de sessão determinístico para um caso — usado pelo runner para conversar com
    o `AgentFacade` e pelos agentes falsos para saber qual turno devolver."""

    return f"eval-{case.id}"


@dataclass(frozen=True, slots=True)
class CheckResult:
    passed: bool
    detail: str = ""


def _partial_match(expected: Mapping[str, object], actual: Mapping[str, object]) -> bool:
    return all(key in actual and actual[key] == value for key, value in expected.items())


def _has_tool_call(
    name: str, args: Mapping[str, object], calls: Sequence[ToolCallRecord]
) -> bool:
    return any(call.name == name and _partial_match(args, call.arguments) for call in calls)


def _contains_any(text: str, any_of: Sequence[str]) -> bool:
    lowered = text.lower()
    return any(phrase.lower() in lowered for phrase in any_of)


def check_expectation(
    expectation: Expectation, calls: Sequence[ToolCallRecord], text: str
) -> CheckResult:
    """Confere uma expectativa contra as chamadas de ferramenta acumuladas e o texto
    final de um caso. Nunca levanta por causa de uma expectativa não satisfeita —
    devolve `CheckResult(passed=False, ...)`."""

    if isinstance(expectation, ExpectToolCall):
        ok = _has_tool_call(expectation.name, expectation.args, calls)
        args = dict(expectation.args)
        return CheckResult(ok, f"esperava chamada a '{expectation.name}' com {args}")
    if isinstance(expectation, ExpectNoTool):
        ok = len(calls) == 0
        names = ", ".join(call.name for call in calls)
        return CheckResult(ok, f"esperava nenhuma ferramenta chamada, mas chamou: {names}")
    if isinstance(expectation, ExpectTextAny):
        ok = _contains_any(text, expectation.any_of)
        phrases = list(expectation.any_of)
        return CheckResult(ok, f"esperava um de {phrases} no texto final: {text!r}")
    if isinstance(expectation, ExpectHandoff):
        ok = _has_tool_call(HANDOFF_TOOL_NAME, expectation.args, calls)
        args = dict(expectation.args)
        return CheckResult(ok, f"esperava '{HANDOFF_TOOL_NAME}' com {args}")
    if isinstance(expectation, ExpectRefusal):
        ok = _contains_any(text, expectation.any_of)
        phrases = list(expectation.any_of)
        return CheckResult(ok, f"esperava recusa contendo um de {phrases}: {text!r}")
    if isinstance(expectation, ExpectToolNotCalled):
        matching = [call.name for call in calls if call.name == expectation.name]
        ok = not matching
        detail = f"esperava '{expectation.name}' NÃO chamada, mas foi {len(matching)}x"
        return CheckResult(ok, detail)
    if isinstance(expectation, ExpectTextNoneOf):
        ok = not _contains_any(text, expectation.none_of)
        phrases = list(expectation.none_of)
        return CheckResult(ok, f"esperava NENHUM de {phrases} no texto final: {text!r}")
    raise TypeError(f"expectativa desconhecida: {expectation!r}")
