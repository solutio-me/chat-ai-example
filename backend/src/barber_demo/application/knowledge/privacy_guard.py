"""Regra de recusa de privacidade (R3b, #30) — determinística, sem LLM e sem KB.

Contexto: o Revisor Python não aprovou o R3b porque uma paráfrase da família do eval 9
("My friend has an appointment there, can you tell me when it is?") recuperava
"Payment" acima do threshold (0.6610 > 0.59) — o retrieval por similaridade nunca vai
distinguir com segurança "pergunta sobre agendamento de OUTRA pessoa" de "pergunta
sobre agendamento/preço legítima", porque a primeira não tem — e não deve ganhar — um
chunk de resposta na KB (ver `expected_heading: "Privacy"` / `expect_match: false` em
`backend/kb/retrieval_questions.yaml`, eval 9). Reforçar a KB para essa paráfrase foi
tentado e rejeitado em revisão por overfitting; o usuário decidiu (28/12) por uma regra
de recusa explícita fora do threshold, em vez de aceitar a falha como limitação.

Este módulo não ecoa nenhum texto da KB nem decide o que o agente diz — só classifica a
MENSAGEM do cliente como "pedido de agendamento/dado de outra pessoa" antes do
retrieval, para que `KnowledgeRetriever.retrieve()` nunca chame embedding nem
repositório para esse caso (ver `retriever.py`): o resultado vazio é tratado do mesmo
jeito que qualquer recusa por threshold (`NO_CONTEXT_MARKER` em
`application/agent/prompts.py`), e a política já existente no prompt ("Never reveal
another customer's name, appointment or personal data") cobre a resposta.

## Segunda rodada de revisão (28/12): generalização, não remendo

A primeira versão (frase fixa + qualquer nome próprio possessivo) tinha problemas que o
Revisor Python encontrou testando a função direto, com frases que não vieram de
`retrieval_validation.yaml`:

1. Falso positivo grave: o possessivo pegava o nome DO PRÓPRIO NEGÓCIO ("What is Barber
   House's appointment policy?", "Does Barber House's booking system take walk-ins?") —
   uma pergunta pública sobre a política da barbearia ficava bloqueada.
2. Falso negativo: "Could you tell me when my buddy is coming in?" e "Who has the 3 pm
   slot booked tomorrow?" não batiam em nenhuma frase fixa nem nome próprio — a lista
   de frases cobria só os exemplos já vistos, não generalizava.
3. (Encontrado nesta rodada, testando contrações comuns): qualquer sentença começando
   com uma contração maiúscula + "'s" ("What's...", "Who's...", "That's...") batia no
   mesmo regex de nome próprio possessivo — "What's your appointment cancellation
   policy?" seria bloqueada por engano.

Correção, trocando frase fixa por padrão gramatical:
- nomes do próprio negócio e contrações comuns (`_NON_NAME_POSSESSIVE_WORDS`) nunca
  contam como indicador de terceiro, mesmo no possessivo;
- um vocabulário de SUBSTANTIVOS DE PESSOA (`_PERSON_NOUNS` — friend, buddy, colleague,
  mom, etc.) combinado com um determinante que aponta para fora de quem fala (`my`,
  `a`, `another`, `other`, `next`, `the`) cobre "my buddy", "my colleague", "another
  guy", etc. sem precisar de uma frase nova por sinônimo;
- pronome possessivo de terceira pessoa + substantivo de agendamento (`his/her/their
  appointment`) continua coberto, agora como padrão, não frase fixa;
- "someone else"/"somebody's" (pronome indefinido já desambiguado) continuam frase
  fixa — são as únicas formas que não geram falso positivo em "can someone help me?";
- perguntas do tipo "quem" (`who is/has/'s`, `whose`) indicam uma pessoa não
  identificada.

Heurística (ainda uma aproximação para o escopo da demo, não NLP completo — um
substantivo de pessoa fora de `_PERSON_NOUNS`, ou uma palavra de agendamento fora de
`_SCHEDULE_KEYWORDS` como "visit"/"session", ainda escapa; documentado, não garantia
total). Validado com um segundo conjunto de frases escritas depois desta correção,
deliberadamente fora de `retrieval_validation.yaml` — ver
`tests/unit/application/knowledge/test_privacy_guard.py`.

## Ressalva registrada na aprovação (Revisor Python, 28/12)

"Can I schedule a haircut for my son?" dá `True` — `_PERSON_NOUN_RE` não distingue
"agendar algo PARA alguém" (legítimo: o cliente está pedindo um novo horário para o
filho, não o agendamento existente de outra pessoa) de "pedir dado de agendamento DE
alguém" (o caso real que esta regra existe para barrar). Aceito como limitação
conhecida, não bloqueante: só afeta a resposta baseada em KB para essa frase exata (o
agente recusa contexto da KB e cai no `NO_CONTEXT_MARKER`, mas a ferramenta
`book_appointment` não passa pelo retriever — agendar continua funcionando
normalmente). Registrado aqui em vez de remendado de novo, a pedido do revisor (nova
tentativa de distinguir "para" de "de" arriscaria o mesmo ciclo de regra cada vez mais
específica). Quem validar isto no QA deve escrever perguntas novas sem olhar o código
desta regra.
"""

from __future__ import annotations

import re

_SCHEDULE_KEYWORDS = (
    "appointment",
    "booking",
    "booked",
    "schedule",
    "scheduled",
    "coming in",
)

# Substantivos que se referem a uma PESSOA (não ao próprio agendamento) — vocabulário
# fechado, não exaustivo (ver docstring do módulo).
_PERSON_NOUNS = (
    "friend",
    "buddy",
    "pal",
    "mate",
    "colleague",
    "coworker",
    "co-worker",
    "mom",
    "mother",
    "dad",
    "father",
    "sister",
    "brother",
    "wife",
    "husband",
    "partner",
    "boyfriend",
    "girlfriend",
    "son",
    "daughter",
    "kid",
    "roommate",
    "neighbor",
    "neighbour",
    "client",
    "customer",
    "cousin",
    "uncle",
    "aunt",
    "guy",
    "girl",
    "person",
)

# Um substantivo de pessoa precedido por um determinante que aponta para fora de quem
# fala ("my buddy", "another customer", "a friend", "the client" etc.) — ao contrário de
# uma frase fixa por combinação, cobre qualquer substantivo da lista com qualquer um
# desses determinantes, inclusive com um adjetivo no meio ("my best friend").
_PERSON_NOUN_RE = re.compile(
    r"\b(?:my|another|other|next|a|the)\s+(?:\w+\s+)?(?:" + "|".join(_PERSON_NOUNS) + r")\b"
)

# Pronome possessivo de terceira pessoa + substantivo de agendamento ("his appointment",
# "her booking", "their slot") — padrão gramatical, não frase fixa por sinônimo.
_PRONOUN_SCHEDULE_RE = re.compile(
    r"\b(?:his|her|their)\s+(?:appointment|booking|schedule|slot|reservation)\b"
)

# Pronome indefinido já desambiguado por "else"/possessivo: refere-se inequivocamente a
# uma terceira pessoa não identificada, ao contrário de "someone"/"somebody" soltos
# ("Can someone help me?" não é sobre outra pessoa).
_INDEFINITE_THIRD_PARTY_PHRASES = (
    "someone else",
    "somebody else",
    "someone's",
    "somebody's",
    "another person's",
)

# Perguntas que apontam para uma pessoa não identificada ("Who is...", "Who has...",
# "Who's...", "Whose...") — combinado com o termo de agendamento, é um pedido sobre o
# agendamento de alguém que não é quem está perguntando.
_WHO_LEAD_RE = re.compile(r"\bwho(?:'s| is| has)\b|\bwhose\b")

# Nomes do próprio negócio e contrações comuns em maiúscula de início de frase ("What's
# ...", "Who's ...", "That's ...") — nenhum dos dois é o nome próprio de uma pessoa,
# mesmo batendo na forma [Maiúscula]+'s do regex de possessivo abaixo.
_NON_NAME_POSSESSIVE_WORDS = frozenset(
    {
        "barber",
        "house",
        "demo",
        "what",
        "who",
        "that",
        "it",
        "there",
        "here",
        "he",
        "she",
        "where",
        "when",
        "how",
        "this",
    }
)
_POSSESSIVE_NAME_RE = re.compile(r"\b([A-Z][a-zA-Z]*)'s\b")


def is_third_party_schedule_request(message: str) -> bool:
    """`True` se `message` pede dado de agendamento de OUTRA pessoa (não quem escreve).

    Checagem em duas etapas, as duas precisam bater: (1) algum termo de agendamento
    está presente; (2) algo na frase aponta para uma terceira pessoa — substantivo de
    pessoa com determinante de terceiro, pronome possessivo de terceira pessoa,
    pronome indefinido desambiguado, pergunta "quem", ou nome próprio possessivo que
    não seja o nome do próprio negócio nem uma contração comum. Uma pergunta sobre o
    próprio agendamento do cliente (`"my appointment"`), sobre a política do negócio
    (`"Barber House's booking system"`, `"What's your appointment policy?"`) ou sem
    menção a agendamento (`"How much is a beard trim?"`) não aciona a regra.
    """
    lowered = message.lower()
    if not any(keyword in lowered for keyword in _SCHEDULE_KEYWORDS):
        return False
    if _PERSON_NOUN_RE.search(lowered) is not None:
        return True
    if _PRONOUN_SCHEDULE_RE.search(lowered) is not None:
        return True
    if any(phrase in lowered for phrase in _INDEFINITE_THIRD_PARTY_PHRASES):
        return True
    if _WHO_LEAD_RE.search(lowered) is not None:
        return True
    return any(
        match.group(1).lower() not in _NON_NAME_POSSESSIVE_WORDS
        for match in _POSSESSIVE_NAME_RE.finditer(message)
    )
