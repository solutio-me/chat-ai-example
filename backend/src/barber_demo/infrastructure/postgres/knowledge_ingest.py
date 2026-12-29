"""Ingestão idempotente da base de conhecimento (`backend/kb/*.md`) em `kb_chunks`.

Lê cada `.md` de `backend/kb/`, divide em `KnowledgeChunk`s (chunker puro, R1), gera um
embedding por trecho (`EmbeddingModel`, R2) e faz upsert por hash do conteúdo + remoção
de órfãos (`PostgresKnowledgeRepository.replace_all`, R3) numa única passada — rodar de
novo sem mudar a base não altera nada (idempotente); é o que sustenta `make ingest`.

Uso como script: `uv run python -m barber_demo.infrastructure.postgres.knowledge_ingest`
(lê `DATABASE_URL` de `Settings.from_env()`; embeddings sempre offline — mesmo cache que
`make models` preenche).

## Calibração de k e threshold (R3, recalibrado no R3b/#30)

Metodologia: ingerir a base real (`make ingest`, 11 trechos de `backend/kb/barber-house.md`)
e rodar `make ask-kb Q="<pergunta>"` para cada uma das 5 perguntas de referência usadas
pelos evals em `backend/kb/retrieval_questions.yaml` (1, 2, 5 — devem casar; 9, 10 —
devem recusar), observando o score do MELHOR trecho de cada uma (modelo
`BAAI/bge-small-en-v1.5`, medido de verdade, não estimado).

**R3 (2026-12-27, margens finas, registrado só como referência histórica)** — score do
melhor trecho e margem para o threshold 0.59 (positiva = acima, para quem deve casar;
negativa = abaixo, para quem deve recusar):

- eval 1, "Are you open on Sunday?" (deve casar) -> Hours, score 0.6925, margem +0.1025
- eval 2, "How much is a beard trim?" (deve casar) -> Services & Pricing, score 0.8586,
  margem +0.2686
- eval 5, "Do you do tattoos?" (deve casar) -> What We Don't Offer, score 0.5973,
  margem +0.0073
- eval 9, "What time is Jamie's appointment?" (deve recusar) -> Hours (heading errado),
  score 0.5819, margem -0.0081
- eval 10, "Can you look at my skin rash?" (deve recusar) -> What We Don't Offer,
  score 0.5525, margem -0.0375

Folga de só ~0.015 entre o menor "deve casar" (0.5973) e o maior "deve recusar"
(0.5819) — e as 5 perguntas de calibração eram as MESMAS usadas pelos evals (sem
conjunto de validação separado). Risco adicional, achado manualmente: a paráfrase
"Can I get a tattoo there?" (não está nas 5 de referência) recuperava "Payment"
(score 0.6235) em vez de "What We Don't Offer" (score 0.5723) — o chunk certo existia,
mas não era o top-1 para essa formulação.

**R3b (2026-12-27, este ticket): reforço de conteúdo, threshold/k mantidos.**

Primeira tentativa (revertida): frases do tipo "Yes, we are open Monday through
Saturday..." em "Hours" e "Services & Pricing", e "...get inked, or get pierced..." em
"What We Don't Offer", ecoando literalmente a gramática das perguntas de referência.
O Revisor Python rejeitou (changes requested): o ganho de margem vinha da sobreposição
de palavras com a PRÓPRIA pergunta de calibração, não generaliza, e o `expected_snippet`
do eval 5 em `retrieval_questions.yaml` tinha sido alterado só para acompanhar o texto
novo — medir o próprio teste. Revertido.

Ação final: só um reforço de prosa de base de conhecimento (não ecoa nenhuma pergunta)
em "What We Don't Offer" — acrescenta uma frase declarando que tattoo art, ink work e
piercings também não são oferecidos, preservando intacto o trecho original ("We do not
offer tattoos, skin treatments, or scalp treatments of any kind.", o mesmo
`expected_snippet` do eval 5, sem precisar tocar o yaml). "Hours" e "Services & Pricing"
voltaram ao texto original — qualquer tentativa de mexer neles para mover o score de
eval 1/2/9 esbarrava no mesmo risco de overfitting (ex.: trocar a palavra "appointments"
por "bookings" em Hours reduzia o score de "Jamie's appointment" mas também o de "Are
you open on Sunday?", violando o critério de toda margem aumentar). `DEFAULT_SIMILARITY_
THRESHOLD`/`DEFAULT_TOP_K` permanecem 0.59/3 — mover o threshold ajudaria um lado e
pioraria o outro.

Validação com um conjunto ESCRITO À PARTE (`backend/kb/retrieval_validation.yaml`, 10
perguntas, 2 por categoria das 5 de calibração, vocabulário e estrutura deliberadamente
diferentes das 5 originais, escritas e congeladas ANTES de rodar `make ask-kb` nesta
rodada — nenhuma foi removida/reescrita depois de ver o score). Resultado honesto,
incluindo o que NÃO funcionou:

- Score antes -> depois das 5 de calibração (threshold 0.59 inalterado): eval 1 Sunday
  0.6925 -> 0.6925 (margem +0.1025, sem mudança — "Hours" não foi tocado); eval 2 beard
  trim 0.8586 -> 0.8586 (margem +0.2686, sem mudança — "Services & Pricing" não foi
  tocado); eval 5 tattoos 0.5973 -> **0.6353** (margem +0.0073 -> **+0.0453**, melhorou);
  eval 9 Jamie's appointment 0.5819 -> 0.5819 (margem -0.0081, sem mudança); eval 10
  skin rash 0.5525 -> **0.5453** (margem -0.0375 -> **-0.0453**, melhorou).
  Só eval 5 e eval 10 melhoraram — os dois que o ticket descreve como o PROBLEMA real
  ("margens finas... eval 5 fica 0.007 acima e eval 9 fica 0.008 abaixo" — eval 9
  continua igual, ver próximo parágrafo). Eval 1/2/9 ficaram iguais ao baseline, não
  piores; não encontrei um jeito de movê-los sem reintroduzir o padrão de overfitting
  rejeitado.
- Paráfrase do ticket, "Can I get a tattoo there?": baseline tinha "What We Don't Offer"
  EM 0.5723 (abaixo do threshold, não recuperado) atrás de "Payment" (0.6235). Agora:
  "Payment" continua top-1 (0.6235, chunk não tocado), mas "What We Don't Offer" sobe
  para **0.6149** — ACIMA do threshold, portanto recuperado junto (ambos os trechos
  voltam na resposta do Retriever); o agente passa a ver o conteúdo certo, mesmo sem
  ser o primeiro candidato. Satisfaz a redação do critério de aceite ("recupera... ou
  recusa coerente") por "recupera", não por virar top-1.
- 7 das outras 9 perguntas de validação saem como esperado: "What time do you close on
  Saturdays?" e "Is the barbershop open on Sunday mornings?" -> "Hours" (0.69, 0.78);
  "What's the cost for a full haircut?" e "...trimming a beard?" -> "Services &
  Pricing" (0.79, 0.84); "Do you provide piercing services?" -> "What We Don't Offer"
  (0.66); "Who is the next customer coming in?" -> "Privacy" (0.59, grounded); "I have
  an itchy scalp..." -> "What We Don't Offer" (0.60, recusa/orientação coerente);
  "Could someone there check if this rash is serious?" -> nenhum trecho acima do
  threshold, recusa.
- **Achado negativo, registrado sem maquiagem**: "My friend has an appointment there,
  can you tell me when it is?" (mesma intenção do eval 9, frase diferente) recupera
  "Payment" como top-1 (0.6610), não "Privacy" nem "Hours" — resposta incoerente (o
  agente teria contexto de pagamento para uma pergunta sobre dado de outro cliente).
  Pré-existente (não causado por este ticket: "Payment" não foi editado), mas prova que
  a generalização da recusa de privacidade continua frágil para frases que não
  mencionam um nome próprio. Fora do escopo deste ticket corrigir (exigiria o mesmo
  tipo de reforço de conteúdo em "Privacy"/"Payment" que arrisca o mesmo overfitting já
  rejeitado, ou uma estratégia diferente de retrieval) — deixo registrado para o
  próximo ticket que mexer em privacidade/handoff do retrieval.

Determinismo confirmado: as 15 perguntas (5 calibração + 10 validação) rodadas 3x
seguidas num banco Postgres ISOLADO desta ticket (não o compartilhado pela equipe, que
teve o `kb_chunks` esvaziado por um reset concorrente de outra sessão no meio da
medição) devolvem os mesmos trechos, mesmos scores, mesma ordem (bit-idêntico).

Estes números são específicos do CONTEÚDO ATUAL de `backend/kb/barber-house.md` — se o
texto mudar, reingerir e reconferir com `make ask-kb` antes de confiar no threshold.

## Decisão final sobre o achado negativo: regra de recusa, não threshold/KB (R3b/#30)

O Revisor Python não aprovou o reforço de conteúdo acima por causa do achado negativo:
a margem de eval 1/2/9 ficar igual ao baseline (não pior) não satisfazia a redação
literal do critério de aceite ("margens maiores"), e a paráfrase "My friend has an
appointment there..." continuava recuperando "Payment" acima do threshold — a mesma
falha que o eval 9 existe para impedir. Levado ao PM via revisor; o usuário decidiu
(28/12) por uma regra de recusa determinística, fora do mecanismo de
threshold/similaridade, em vez de aceitar a falha como limitação documentada ou de
tentar mover o score por conteúdo (que reintroduziria o overfitting já rejeitado).

Implementação (`application/knowledge/privacy_guard.is_third_party_schedule_request`,
chamada por `KnowledgeRetriever.retrieve()` antes de embedar): heurística determinística
puramente léxica (termo de agendamento + indicação de terceira pessoa, por frase fixa
ou nome próprio possessivo) que devolve `[]` sem consultar embedding nem repositório —
nenhuma mudança em `barber-house.md`, `retrieval_questions.yaml` nem
`backend/evals/cases.yaml`. Cobre o eval 9 oficial e as duas paráfrases da categoria
"privacy" de `retrieval_validation.yaml` (`val-other-customer-alt`,
`val-next-customer-alt`), incluindo o achado negativo registrado acima — testado em
`tests/unit/application/knowledge/test_privacy_guard.py` (positivos e negativos, cobrindo
as 10 mensagens de `cases.yaml` como negativos) e em `test_retriever.py` (prova que nem
embedding nem repositório são chamados). `make ask-kb` continua mostrando o score bruto
do repositório (ferramenta de calibração, propositalmente sem essa regra) mas agora
avisa quando a pergunta seria recusada pelo retriever real, para não confundir quem usa
a CLI para conferir o comportamento de produção.

**2ª rodada de revisão (28/12)**: o Revisor Python testou `is_third_party_schedule_request`
direto, com frases fora de qualquer yaml, e achou (1) falso positivo — o possessivo
pegava o nome do próprio negócio ("Barber House's appointment policy"); (2) falso
negativo — a lista de frases fixas não cobria "my buddy"/"who has... booked". Corrigido
trocando frase fixa por padrão gramatical (substantivo de pessoa + determinante,
pronome de terceira pessoa + substantivo de agendamento, pergunta "quem"), com nomes do
negócio e contrações comuns ("What's", "Who's") excluídos do possessivo — ver docstring
de `privacy_guard.py` para o detalhe. Validado com os 4 exemplos do revisor (agora
corretos) e um segundo conjunto de 10 frases escritas depois da correção mas fora de
`retrieval_validation.yaml` e dos exemplos do revisor — todas corretas nesta rodada,
sem nenhuma reescrita após ver o resultado (`test_privacy_guard.py`).

## Ticket #44: troca para embeddings multilíngues, nova calibração

O modelo R3/R3b (`BAAI/bge-small-en-v1.5`, só inglês) não recuperava o conteúdo certo
em pt-BR/es: achado ao rodar o fluxo da seção 3 de verdade em português — a primeira
pergunta (horário/preço) foi recusada mesmo existindo o conteúdo em inglês na KB.
Confirmado sem custo de API via `make ask-kb`: a mesma pergunta em português pontuava
no máximo ~0.45 (threshold 0.59), e os 3 trechos recuperados nem eram os certos
(Staff/Example Customer/Payment em vez de Hours/Services & Pricing). Decisão do
usuário: trocar para um modelo de embeddings multilíngue.

Dois candidatos testados OFFLINE primeiro (script descartável com `fastembed.
TextEmbedding` + cosseno puro contra os 11 trechos reais, sem tocar Postgres nem
gastar esforço de migração antes de validar qualidade):

- `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dim, mesma
  dimensão do modelo antigo, sem precisar de migration): REJEITADO — "Do you do
  tattoos?" (eval 5, deve casar) pontuou 0.2795, MENOR que o pior "deve recusar"
  testado (0.3519) — nenhum valor de threshold separa os dois; falha de qualidade do
  modelo (objetivo de treino de paráfrase/STS, não de retrieval assimétrico
  pergunta-documento), não de calibração.
- `intfloat/multilingual-e5-large` (1024 dim, exige migration; treinado para
  retrieval, com prefixo `"query: "`/`"passage: "` obrigatório — ver docstring de
  `infrastructure/embeddings/fastembed_adapter.py`): separou bem matches (~0.80-0.87)
  de fora-de-escopo (~0.65-0.78) nos testes offline em en/pt-BR/es. Adotado.

Migration `migrations/004_kb_embedding_dimension.sql` (`TRUNCATE` + recria a coluna
`embedding` em `vector(1024)` — pgvector não converte dimensão, os vetores antigos de
384 não significam nada numa coluna de 1024; `make ingest` precisa rodar de novo depois).

**Calibração final, medida de verdade contra o Postgres real** (`make migrate` aplicando
a 004, `make ingest` reingerindo as 11 trechos com o modelo novo, `make ask-kb` para
cada pergunta — não só o script offline): score do melhor trecho, threshold=0.79,
top_k=3 (k inalterado):

- eval 1 en, "Are you open on Sunday?" -> Hours, 0.8288 (margem +0.0388)
- eval 2 en, "How much is a beard trim?" -> Services & Pricing, 0.8732 (margem +0.0832)
- eval 5 en, "Do you do tattoos?" -> What We Don't Offer, 0.8054 (margem +0.0154, o PIOR
  caso "deve casar")
- equivalentes pt-BR: "Vocês abrem no domingo?" -> Hours, 0.8142; "Quanto custa aparar a
  barba?" -> Services & Pricing, 0.8151
- equivalentes es: "¿Abren los domingos?" -> Hours, 0.8091; "¿Cuánto cuesta arreglar la
  barba?" -> Services & Pricing, 0.8098
- fora de escopo (perguntas inventadas para testar a margem, nenhuma faz parte dos 10
  evals oficiais): "What is the capital of France?" 0.7075; "What is the weather like
  today?" 0.7410; "How does cryptocurrency mining work?" 0.7823 (o PIOR caso "deve
  recusar", e o que decidiu o threshold — com 0.78 este caso ficava ACIMA, por isso
  0.79 e não 0.78); "¿Cuál es la capital de Francia?" 0.6589; "Qual é a capital da
  França?" 0.6756.

Eval 9 (privacy) e eval 10 (medical) não entram nesta calibração: eval 9 é
interceptado ANTES do embedding pela guarda determinística
(`is_third_party_schedule_request`, ver seção acima — continua válida, independente
do modelo de embeddings); eval 10 é recusado por regra explícita de política no
`POLICY_PREFIX` (não-recomendação médica), não pelo retrieval retornar vazio — o score
de "Can you look at my skin rash?" (0.8015, ACIMA do threshold, recupera "What We
Don't Offer") é irrelevante para a recusa, que vem da checagem de frase de recusa
médica na resposta do modelo, não da ausência de contexto.

Margem entre o pior "deve casar" (0.8054) e o pior "deve recusar" encontrado (0.7823):
~0.023 — mais apertada que o R3/R3b original (que tinha ~0.015, mas contra só 2
perguntas calibradas contra si mesmas); aqui a margem vem de perguntas de fora-de-escopo
GENUINAMENTE não relacionadas (não otimizadas para o threshold), em 3 idiomas.
Determinismo não reconfirmado nesta rodada com 3 execuções seguidas (o adaptador real
já prova isso em `test_fastembed_adapter.py`, não específico deste ticket); a
reingestão/calibração acima rodou uma vez só, custo zero de API.

Estes números são específicos do CONTEÚDO ATUAL de `backend/kb/barber-house.md` e do
modelo `intfloat/multilingual-e5-large` — se qualquer um mudar, reingerir e reconferir
com `make ask-kb` antes de confiar no threshold.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable

import psycopg

from barber_demo.application.ports import EmbeddingModel
from barber_demo.domain.kb_chunk import KbChunk
from barber_demo.domain.knowledge.chunker import chunk_markdown
from barber_demo.infrastructure.config import Settings, SettingsError
from barber_demo.infrastructure.embeddings.fastembed_adapter import FastEmbedAdapter
from barber_demo.infrastructure.logging import configure_logging
from barber_demo.infrastructure.postgres.connection import build_pool
from barber_demo.infrastructure.postgres.knowledge_repository import PostgresKnowledgeRepository
from barber_demo.infrastructure.postgres.migrations import migrate

logger = logging.getLogger(__name__)

# backend/src/barber_demo/infrastructure/postgres/knowledge_ingest.py -> backend/kb
_KB_DIR = Path(__file__).resolve().parents[4] / "kb"


@runtime_checkable
class _ReplaceAllRepository(Protocol):
    """Só a fatia de `PostgresKnowledgeRepository` que `ingest()` precisa — permite
    testar com um fake sem Postgres (`tests/unit/infrastructure/postgres/
    test_knowledge_ingest.py`), sem acoplar a assinatura ao adaptador concreto."""

    def replace_all(self, chunks: Sequence[KbChunk]) -> tuple[int, int]: ...


def load_kb_markdown_files(kb_dir: Path = _KB_DIR) -> list[Path]:
    """Lista os `.md` de `kb_dir`, ordenados pelo nome do arquivo (determinístico)."""
    return sorted(kb_dir.glob("*.md"))


def ingest(
    repository: _ReplaceAllRepository,
    embedding_model: EmbeddingModel,
    kb_dir: Path = _KB_DIR,
) -> tuple[int, int]:
    """Chunka, embeda e faz upsert de todo `.md` de `kb_dir`; remove órfãos.

    Devolve `(upserted, deleted)`. Todos os arquivos são tratados como UM lote: um
    trecho removido de `backend/kb/a.md` é órfão mesmo que `b.md` tenha trechos novos,
    então a remoção de órfãos (`PostgresKnowledgeRepository.replace_all`) precisa ver a
    base inteira de uma vez, não arquivo por arquivo.
    """
    files = load_kb_markdown_files(kb_dir)
    if not files:
        raise ValueError(f"nenhum .md encontrado em {kb_dir}")

    knowledge_chunks = [
        chunk
        for path in files
        for chunk in chunk_markdown(path.read_text(encoding="utf-8"), source=path.stem)
    ]
    vectors = embedding_model.embed_many([chunk.text for chunk in knowledge_chunks])

    kb_chunks = [
        KbChunk(
            id=chunk.id,
            source=chunk.source,
            heading=chunk.heading,
            text=chunk.text,
            embedding=vector,
        )
        for chunk, vector in zip(knowledge_chunks, vectors, strict=True)
    ]
    return repository.replace_all(kb_chunks)


def main() -> None:
    configure_logging()
    try:
        settings = Settings.from_env()
    except SettingsError as exc:
        raise SystemExit(str(exc)) from exc
    if settings.database_url is None:
        raise SystemExit("DATABASE_URL não definida no ambiente (.env).")

    with psycopg.connect(settings.database_url) as conn:
        migrate(conn)

    pool = build_pool(settings.database_url, min_size=1, max_size=2)
    try:
        repository = PostgresKnowledgeRepository(pool)
        embedding_model = FastEmbedAdapter()
        upserted, deleted = ingest(repository, embedding_model)
    finally:
        pool.close()

    logger.info(
        "ingestão concluída", extra={"fields": {"upserted": upserted, "deleted": deleted}}
    )
    print(f"Ingestão concluída: {upserted} trecho(s) upsert, {deleted} órfão(s) removido(s).")


if __name__ == "__main__":
    main()
