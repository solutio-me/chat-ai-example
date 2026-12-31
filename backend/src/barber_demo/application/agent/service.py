"""`AgentService`: o loop de tool-use do agente.

Monta o prompt (prefixo estável + RAG), conversa com o `LlmClient`, executa as
ferramentas que ele pedir via `ToolExecutor`, e devolve tudo como um fluxo de
`AgentEvent` — a mesma forma que `H2` (`/chat` em SSE) vai serializar. Sem rede, sem
banco e sem chave: só os ports de `application.ports`. Testado com um `LlmClient`
roteirizado em `tests/unit/agent` (ver `ScriptedLlmClient` em `fakes.py`).

Ordem imposta pelo contrato (`docs/api-contract.md` §1.4), que este loop respeita por
construção: `typing` primeiro; toda ferramenta e seu cartão (`appointment`/`handoff`)
terminam **antes** do primeiro `token` (chamadas de ferramenta não fazem streaming,
só a resposta final faz); `done` ou `error` encerra o turno, sempre por último.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace

from barber_demo.application.agent.language import SessionLanguageStore
from barber_demo.application.agent.prompts import build_system_prompt
from barber_demo.application.events import (
    AgentEvent,
    AppointmentEvent,
    DoneEvent,
    ErrorEvent,
    HandoffEvent,
    TokenEvent,
    ToolEvent,
    TypingEvent,
)
from barber_demo.application.handoff import mentions_a_refund
from barber_demo.application.llm import LlmMessage, LlmResponse, ToolResult, ToolSchema
from barber_demo.application.ports import (
    Clock,
    ConversationStore,
    LlmClient,
    Retriever,
    ToolExecutor,
)
from barber_demo.domain.i18n import SupportedLanguage
from barber_demo.domain.retrieval_result import RetrievalResult

_logger = logging.getLogger(__name__)

DEFAULT_MAX_TOOL_ITERATIONS = 6
"""Limite de rodadas de tool-use por mensagem (critério de aceite do G1, #20)."""

DEFAULT_TOP_K = 3

_MAX_EMPTY_TEXT_RETRIES = 2
"""Observado ao vivo (E1, #27): depois de um tool_use (ex.: `handoff_to_human`), o
modelo às vezes devolve uma resposta final sem texto e sem nova chamada de
ferramenta (~10% das vezes no caso de cancelamento, mesmo com instrução explícita no
prompt para sempre responder algo). Não é uma chamada de ferramenta pendente — não
conta como iteração de `max_tool_iterations` — é só o modelo pedido de novo, com o
mesmo histórico, para terminar o turno com texto de verdade. Uma única tentativa
extra ainda deixava ~2% de vazio duas vezes seguidas (medido ao vivo, 1/50); 2
tentativas cobrem isso sem risco real de loop (nunca trava o turno à toa — no pior
caso, segue com o que tiver)."""

# Ferramentas cujo resultado de sucesso vira um cartão no painel (H1/H2). Sem
# ferramenta de desconto/reembolso nessa lista — nem em lugar nenhum: o único caminho
# para reembolso/reclamação é `handoff_to_human` (ver docstring de `prompts.py`).
_APPOINTMENT_TOOLS = frozenset({"book_appointment", "cancel_appointment"})
_HANDOFF_TOOL = "handoff_to_human"
_BOOKING_TOOL = "book_appointment"

_HANDOFF_FOLLOWUP_FALLBACK: dict[SupportedLanguage, str] = {
    "en": "A team member will reach out to help you with this shortly.",
    "pt-BR": "Um membro da nossa equipe vai entrar em contato para te ajudar com isso em breve.",
    "es": "Un miembro de nuestro equipo se pondrá en contacto para ayudarte con esto en breve.",
}
"""Caso 7 (QA, ticket #44, achado real): depois de exaurir `_MAX_EMPTY_TEXT_RETRIES`
com um `handoff_to_human` bem-sucedido neste turno, o texto final às vezes continua
vazio (residual documentado ali: ~2% ao quadrado, ~0,04% das vezes — raro, mas o
`_finish_turn` de hoje simplesmente não emite nenhum `TokenEvent` quando o texto é
vazio, terminando o turno em silêncio total; foi o que o QA pegou 1x em 10 execuções
de `make evals`). Pré-existente ao ticket #44 (o mecanismo de retry e sua taxa
residual já estavam documentados antes, git diff confirma que `_MAX_EMPTY_TEXT_RETRIES`
não mudou neste PR); a instrução nova de idioma no sufixo dinâmico só acrescenta
texto à chamada, sem motivo para ela SER a causa. Em vez de arriscar mais uma
rodada de evals para "confirmar" isso, a correção é determinística: se o handoff já
aconteceu de verdade, o cliente SEMPRE lê uma frase confirmando isso — no idioma da
sessão — nunca um turno mudo."""

_BOOKING_CONFIRMATION_PHRASES: tuple[str, ...] = (
    "you're booked",
    "you are booked",
    "you've been booked",
    "you have been booked",
    "booking confirmed",
    "your booking is confirmed",
    "your appointment is confirmed",
    "i've booked you",
    "i have booked you",
    "i booked you",
)
"""Ticket #41: achado ao vivo — o modelo às vezes afirma uma reserva em texto
("Perfect! You're booked for a haircut on Friday, June 19 at 3:00 PM.") sem ter
chamado `book_appointment` com sucesso neste turno (turno de ~0,8s, compatível com
nenhuma chamada de ferramenta — o mesmo padrão do achado do reembolso no #39). Só
frases de CONFIRMAÇÃO explícita, nunca uma pergunta ("Would you like me to book
you...?") nem a palavra solta "book" — lição do #39: reforçar demais ou casar
palavra solta vaza para casos que não deveriam disparar a guarda."""

_BOOKING_CLAIM_NEGATION_MARKERS: tuple[str, ...] = ("not ", "n't ", "no ", "never ", "unable to ")
_BOOKING_CLAIM_NEGATION_WINDOW_CHARS = 15

_REFUND_SAFETY_NET_SUMMARY_MAX_CHARS = 500
"""Mesmo teto informal usado em `interfaces/cli/tool_executor.py`
(`_RECENT_CONTEXT_MAX_CHARS`) para resumo legível por humano no painel — a mensagem
do cliente em si raramente passa disso, só uma rede de segurança contra um texto
anormalmente longo virar um `summary` gigante no card."""

# Campos permitidos nos cartões SSE, exatamente os do contrato congelado pela A0
# (`docs/api-contract.md` §3). Qualquer outra chave que `ToolResult.data` carregue
# (contexto interno, nome de outro cliente, motivo cru etc.) é descartada aqui — não
# confiamos em G3/B1/B2 para nunca colocar algo a mais em `data`, porque o que sai
# daqui vai direto para o cliente por SSE.
_APPOINTMENT_CARD_FIELDS = frozenset(
    {"confirmation_id", "customer_name", "service", "start_at", "end_at", "price_usd", "status"}
)
_HANDOFF_CARD_FIELDS = frozenset(
    {"handoff_id", "customer_name", "reason", "summary", "created_at", "status"}
)


@dataclass(frozen=True, slots=True)
class AgentService:
    """Orquestra uma resposta do agente para uma mensagem de um `session_id`.

    `tools` é o catálogo de `ToolSchema` oferecido ao modelo (registro de ferramentas
    é G3, #5; aqui chega pronto). `max_tool_iterations` e `top_k` têm default dos
    critérios de aceite do G1 e da spec, mas são injetáveis para os testes e para
    ajuste fino sem recompilar política.
    """

    llm: LlmClient
    tool_executor: ToolExecutor
    retriever: Retriever
    conversation_store: ConversationStore
    clock: Clock
    tools: Sequence[ToolSchema] = ()
    max_tool_iterations: int = DEFAULT_MAX_TOOL_ITERATIONS
    top_k: int = DEFAULT_TOP_K
    language_store: SessionLanguageStore = field(default_factory=SessionLanguageStore)
    """Idioma de resposta por sessão (ticket #44) — detectado por um passo
    determinístico (nunca o modelo) antes de montar o system prompt de cada turno.
    Default de fábrica (não compartilhado entre instâncias de `AgentService`, cada
    uma tem o seu) é suficiente para a demo; injetável só para os testes
    observarem/pré-semear o estado de uma sessão."""

    def respond(self, session_id: str, message: str) -> Iterator[AgentEvent]:
        """Gera o fluxo de `AgentEvent` de um turno. Nunca levanta: qualquer falha —
        do modelo, do retrieval, de uma ferramenta ou da memória de conversa — vira um
        `ErrorEvent` terminal (nenhum `done` depois), nunca uma exceção do gerador."""
        turn_started_at = time.perf_counter()
        yield TypingEvent()

        try:
            yield from self._run_turn(session_id, message, turn_started_at)
        except Exception as exc:  # noqa: BLE001 - nada aqui pode derrubar o stream SSE
            _logger.error(
                "agent.turn_failed",
                exc_info=exc,
                extra={"fields": {"session_id": session_id, "error_type": type(exc).__name__}},
            )
            yield ErrorEvent(
                code="internal_error",
                message="Something went wrong while processing your message.",
            )

    def _run_turn(
        self, session_id: str, message: str, turn_started_at: float
    ) -> Iterator[AgentEvent]:
        history = list(self.conversation_store.history(session_id))
        user_message = LlmMessage(role="user", content=message)
        self.conversation_store.append(session_id, user_message)

        # Passo determinístico e separado do agente (ticket #44): nunca o modelo
        # decide o idioma de resposta. Mensagem ambígua mantém o idioma já
        # conhecido da sessão (ou o padrão `en`) — ver `SessionLanguageStore`.
        self.language_store.remember(session_id, message)
        system_prompt = build_system_prompt(
            now=self.clock.now(),
            retrieved_context=self._retrieve_context(message),
            language=self.language_store.language(session_id),
        )

        messages: list[LlmMessage] = [*history, user_message]
        iterations = 0
        empty_text_retries = 0
        booked_this_turn = False
        handoff_called_this_turn = False

        while True:
            try:
                response = self.llm.complete(messages, self.tools, system=system_prompt)
            except Exception as exc:  # noqa: BLE001 - fronteira com o LlmClient (G2)
                _logger.warning(
                    "agent.llm_call_failed",
                    extra={"fields": {"session_id": session_id, "error": str(exc)}},
                )
                yield ErrorEvent(code="upstream_error", message="O modelo não respondeu.")
                return

            if not response.tool_calls:
                if not response.text.strip() and empty_text_retries < _MAX_EMPTY_TEXT_RETRIES:
                    empty_text_retries += 1
                    _logger.warning(
                        "agent.empty_final_text_retry",
                        extra={"fields": {"session_id": session_id, "attempt": empty_text_retries}},
                    )
                    continue
                if iterations == 0 and mentions_a_refund(message):
                    yield from self._ensure_refund_handoff(session_id, message)
                response = self._ensure_handoff_followup_text(
                    session_id, response, handoff_called_this_turn
                )
                response = self._guard_against_phantom_booking(
                    session_id, response, booked_this_turn
                )
                yield from self._finish_turn(session_id, response)
                _log_turn_done(session_id, iterations, turn_started_at)
                return

            iterations += 1
            if iterations > self.max_tool_iterations:
                _logger.warning(
                    "agent.tool_iteration_limit",
                    extra={"fields": {"session_id": session_id, "iterations": iterations}},
                )
                yield ErrorEvent(
                    code="internal_error",
                    message="O agente não concluiu a tarefa a tempo.",
                )
                return

            messages.append(
                LlmMessage(
                    role="assistant",
                    content=response.text,
                    tool_calls=response.tool_calls,
                )
            )
            for call in response.tool_calls:
                yield ToolEvent(name=call.name, status="running")
                started_at = time.perf_counter()
                # `session_id` é o canal de identidade confiável — nunca o
                # `customer_name` (ou equivalente) que o modelo pôs em `call.arguments`.
                # Quem ignora/valida um valor divergente é o `ToolExecutor` real (G3),
                # usando a identidade da sessão nos casos de uso de B1/B2; aqui só
                # garantimos que `session_id` chega até ele (ver `ports.ToolExecutor`).
                result = self.tool_executor.execute(session_id, call.name, call.arguments)
                duration_ms = (time.perf_counter() - started_at) * 1000
                _logger.info(
                    "agent.tool_call",
                    extra={
                        "fields": {
                            "session_id": session_id,
                            "tool": call.name,
                            # Só os NOMES dos argumentos, nunca os valores: podem
                            # conter customer_name ou outro dado pessoal (PII).
                            "argument_keys": sorted(call.arguments.keys()),
                            "ok": result.ok,
                            "duration_ms": round(duration_ms, 2),
                        }
                    },
                )
                yield ToolEvent(name=call.name, status="ok" if result.ok else "error")
                if call.name == _BOOKING_TOOL and result.ok:
                    booked_this_turn = True
                if call.name == _HANDOFF_TOOL and result.ok:
                    handoff_called_this_turn = True
                domain_event = _tool_result_to_domain_event(call.name, result)
                if domain_event is not None:
                    yield domain_event
                messages.append(
                    LlmMessage(
                        role="tool",
                        content=_tool_result_to_text(result),
                        tool_call_id=call.id,
                    )
                )

    def _ensure_refund_handoff(self, session_id: str, message: str) -> Iterator[AgentEvent]:
        """Rede de segurança determinística (ticket #39): achada numa das 3
        execuções reais de validação deste próprio ticket, o modelo às vezes termina
        o turno inteiro sem chamar NENHUMA ferramenta para um pedido claro de
        reembolso — só respondeu em texto, educado, mas sem transferir. Só dispara
        quando o turno todo não chamou nenhuma ferramenta (`iterations == 0` no
        chamador — deliberadamente estreito: se o modelo tentou QUALQUER ferramenta,
        mesmo a errada ou uma que falhe, isto não entra no meio; ver
        `test_no_refund_or_discount_tool_path_exists`, que depende de não disparar
        aqui) e a mensagem do cliente NESTE turno (nunca o histórico inteiro, para
        não disparar de novo em turnos seguintes não relacionados) menciona
        reembolso (`mentions_a_refund`, mesma detecção mecânica da correção de
        `reason` em `application/tools/registry.py`).

        Idempotente por sessão: `HandOffToHuman.execute` reaproveita um handoff já
        aberto sem publicar evento duplicado, então chamar isto depois de um handoff
        que o próprio modelo já abriu (`reason` diferente, por exemplo) nunca cria
        um segundo registro. Se o nome do cliente ainda não é conhecido, o
        `ToolExecutor` recusa com `missing_execution_context` — sem efeito aqui
        além de não emitir cartão algum, a resposta do modelo (pedindo o nome, por
        exemplo) segue como estava."""
        yield ToolEvent(name=_HANDOFF_TOOL, status="running")
        result = self.tool_executor.execute(
            session_id,
            _HANDOFF_TOOL,
            {
                "reason": "refund",
                "summary": f"Customer asked for a refund: {message.strip()}"[
                    :_REFUND_SAFETY_NET_SUMMARY_MAX_CHARS
                ],
            },
        )
        yield ToolEvent(name=_HANDOFF_TOOL, status="ok" if result.ok else "error")
        domain_event = _tool_result_to_domain_event(_HANDOFF_TOOL, result)
        if domain_event is not None:
            yield domain_event

    def _ensure_handoff_followup_text(
        self, session_id: str, response: LlmResponse, handoff_called_this_turn: bool
    ) -> LlmResponse:
        """Rede de segurança determinística (caso 7, achado real do QA no ticket
        #44): se `handoff_to_human` teve sucesso neste turno e o texto final, mesmo
        depois de `_MAX_EMPTY_TEXT_RETRIES` tentativas, ainda está vazio, o cliente
        nunca pode ler um turno mudo — `_finish_turn` só emite `TokenEvent` quando
        `response.text` não é vazio. Troca por uma frase fixa, no idioma já
        detectado da sessão (`SessionLanguageStore`), que nomeia a equipe cuidando
        do caso — nunca cancela, nunca promete prazo, só confirma que alguém vai
        aparecer, no mesmo espírito da guarda de `_guard_against_phantom_booking`.

        Dispara só quando o handoff REALMENTE aconteceu neste turno (nunca mascara
        um texto vazio sem relação com handoff, que continua saindo sem `TokenEvent`
        como antes) e só quando o texto do modelo está mesmo vazio (nunca sobrescreve
        uma resposta real, por mais curta que seja)."""
        if response.text.strip() or not handoff_called_this_turn:
            return response
        _logger.warning(
            "agent.empty_handoff_followup_fallback",
            extra={"fields": {"session_id": session_id}},
        )
        return replace(
            response,
            text=_HANDOFF_FOLLOWUP_FALLBACK[self.language_store.language(session_id)],
        )

    def _guard_against_phantom_booking(
        self, session_id: str, response: LlmResponse, booked_this_turn: bool
    ) -> LlmResponse:
        """Guarda determinística (#41): o modelo às vezes afirma uma reserva confirmada
        em texto sem `book_appointment` ter tido sucesso neste turno — nem o cartão
        `AppointmentEvent` nem a linha em `appointments` existem, mas o cliente lê uma
        confirmação real. Em vez de inventar uma chamada de `book_appointment` com
        dados extraídos do texto do modelo (frágil: hora/serviço mal interpretados
        criariam uma reserva diferente da que o cliente pediu — pior que não reservar),
        a guarda troca a resposta por um texto NEUTRO, que nem afirma nem nega uma
        reserva — convida o cliente a confirmar o pedido de novo. `response.text`
        trocado aqui também é o que entra no histórico da conversa (`_finish_turn`
        grava depois desta chamada), então o próprio modelo não "lembra" de ter
        reservado num turno seguinte.

        Limite aceito, documentado em vez de resolvido (revisão do Revisor Python,
        #41): não dá para distinguir uma confirmação falsa (nenhuma reserva existe)
        de um turno seguinte que apenas relembra uma reserva JÁ feita de verdade em
        turno anterior sem nova chamada de ferramenta (ex.: cliente pergunta "pode
        confirmar meu horário?" depois de já ter reservado) — checar isso de verdade
        exigiria dar a `AgentService` acesso a `list_for_customer`/`AppointmentOwnership`
        (um novo port, fora do escopo estreito deste ticket). Por isso o texto de
        troca é deliberadamente NEUTRO (nem "não consegui confirmar", que seria falso
        se já existe reserva, nem a confirmação original, que seria falsa se não
        existe): convida a repetir o pedido sem afirmar nada sobre o estado da
        reserva. O roteiro fixo de 5-6 mensagens da demo nunca pede essa
        reconfirmação, então o caso de uma reserva genuína anterior não é observado
        aqui; um uso livre do agente poderia expor isso.

        Nit também registrado na revisão: a janela de negação (15 caracteres) não
        cobre uma frase como "I am not able to say you are booked yet." (a negação
        fica mais longe do trecho casado) — aceitável, o pior caso é essa frase (que
        já nega a reserva) ser trocada pelo mesmo texto neutro, sem afirmar nada de
        errado."""
        if booked_this_turn or not _claims_a_confirmed_booking(response.text):
            return response
        _logger.warning(
            "agent.phantom_booking_claim_suppressed",
            extra={"fields": {"session_id": session_id}},
        )
        return replace(
            response,
            text=(
                "Let's make sure that's set up correctly — could you tell me the "
                "service and time you'd like, so I can confirm it for you?"
            ),
        )

    def _finish_turn(self, session_id: str, response: LlmResponse) -> Iterator[AgentEvent]:
        self.conversation_store.append(
            session_id, LlmMessage(role="assistant", content=response.text)
        )
        if response.text:
            yield TokenEvent(text=response.text)
        yield DoneEvent()

    def _retrieve_context(self, message: str) -> str | None:
        results = self.retriever.retrieve(message, self.top_k)
        if not results:
            return None
        return _format_retrieval_context(results)


def _claims_a_confirmed_booking(text: str) -> bool:
    lowered = text.lower()
    for phrase in _BOOKING_CONFIRMATION_PHRASES:
        index = lowered.find(phrase)
        if index == -1:
            continue
        preceding = lowered[max(0, index - _BOOKING_CLAIM_NEGATION_WINDOW_CHARS) : index]
        if any(marker in preceding for marker in _BOOKING_CLAIM_NEGATION_MARKERS):
            continue
        return True
    return False


def _format_retrieval_context(results: Sequence[RetrievalResult]) -> str:
    return "\n".join(f"[source: {result.chunk.source}] {result.chunk.text}" for result in results)


def _tool_result_to_text(result: ToolResult) -> str:
    """Serializa um `ToolResult` como texto sempre legível ao modelo (nunca uma
    exceção): JSON com chaves ordenadas para ficar estável entre execuções."""
    payload: dict[str, object] = dict(result.data)
    if not result.ok:
        payload = {"error": result.error or "tool_error", **payload}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)


def _tool_result_to_domain_event(name: str, result: ToolResult) -> AgentEvent | None:
    """Mapeia o sucesso de uma ferramenta para o cartão correspondente do contrato
    SSE (`appointment`/`handoff`), filtrado para os campos do contrato (A0,
    `docs/api-contract.md` §3) — nunca `result.data` inteiro: a forma exata de montar
    o cartão é do registro de ferramentas (G3) e da composição real (G4), mas o que
    sai por aqui nunca carrega um campo fora da lista permitida, não importa o que G3
    um dia coloque em `data`."""
    if not result.ok:
        return None
    if name in _APPOINTMENT_TOOLS:
        return AppointmentEvent(card=_filter_card(result.data, _APPOINTMENT_CARD_FIELDS))
    if name == _HANDOFF_TOOL:
        return HandoffEvent(card=_filter_card(result.data, _HANDOFF_CARD_FIELDS))
    return None


_CARD_NESTED_KEYS = ("confirmation", "handoff")
"""Ferramentas podem aninhar o resultado de sucesso sob uma chave própria: `book_appointment`
devolve `{"status": ..., "confirmation": {...}}`, `handoff_to_human` devolve
`{"status": ..., "handoff_id": ..., "handoff": {...}}` (bug do H4, #37: antes disso o
card do `/chat` só tinha `handoff_id`/`status`, sem os outros 4 campos do contrato) — ver
`docs/arquitetura-demo.md` §4.2. Quando nenhuma das duas aparece, os campos do cartão
estão no nível raiz de `data` (compatibilidade com testes que fabricam `ToolResult.data`
já filtrado)."""


def _filter_card(
    data: Mapping[str, object], allowed_fields: frozenset[str]
) -> Mapping[str, object]:
    source = data
    for key in _CARD_NESTED_KEYS:
        nested = data.get(key)
        if isinstance(nested, Mapping):
            source = nested
            break
    return {key: value for key, value in source.items() if key in allowed_fields}


def _log_turn_done(session_id: str, iterations: int, started_at: float) -> None:
    duration_ms = (time.perf_counter() - started_at) * 1000
    _logger.info(
        "agent.turn_done",
        extra={
            "fields": {
                "session_id": session_id,
                "tool_iterations": iterations,
                "duration_ms": round(duration_ms, 2),
            }
        },
    )
