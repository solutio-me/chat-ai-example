"""Garante que `backend/kb/` cobre os evals 1, 2 e 5, e não cita cliente real.

`backend/kb/barber-house.md` é a base de conhecimento fictícia (seção 2 da spec);
`backend/kb/retrieval_questions.yaml` são as perguntas de referência (usadas por R3
para calibrar o threshold e por E0 para os evals). Este teste só confere o conteúdo
estático dos dois arquivos — não faz retrieval nenhum (sem embeddings, sem banco).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from barber_demo.domain.knowledge import KnowledgeChunk, chunk_markdown

_KB_DIR = Path(__file__).resolve().parents[3] / "kb"

# Os nomes vetados não ficam no repositório: vêm de um arquivo local ignorado pelo
# git (`.local/real-client-names.txt` na raiz, um nome por linha; `#` comenta).
_NAMES_FILE = Path(__file__).resolve().parents[4] / ".local" / "real-client-names.txt"


def _real_client_names() -> list[str]:
    """Lê os nomes vetados; sem o arquivo local, pula o teste com aviso explícito."""
    if not _NAMES_FILE.is_file():
        pytest.skip(
            f"lista de nomes vetados ausente ({_NAMES_FILE.name} em .local/): "
            "a checagem de cliente real NÃO rodou"
        )
    names = [
        line.strip()
        for line in _NAMES_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not names:
        pytest.skip(f"{_NAMES_FILE.name} está vazio: a checagem de cliente real NÃO rodou")
    return names


def _kb_text() -> str:
    return (_KB_DIR / "barber-house.md").read_text(encoding="utf-8")


def _kb_chunks() -> list[KnowledgeChunk]:
    return chunk_markdown(_kb_text(), source="barber-house")


def _questions() -> list[dict[str, object]]:
    raw = (_KB_DIR / "retrieval_questions.yaml").read_text(encoding="utf-8")
    loaded: dict[str, object] = yaml.safe_load(raw)
    questions = loaded["questions"]
    assert isinstance(questions, list)
    return questions


def _normalize(text: str) -> str:
    """Colapsa quebras de linha de parágrafo (wrap do Markdown) em um espaço só."""
    return re.sub(r"\s+", " ", text)


def test_kb_file_front_matter_marks_it_as_fictional() -> None:
    text = _kb_text()
    assert text.startswith("---\n")
    assert "fictional: true" in text


def test_kb_has_no_real_client_name() -> None:
    text = _kb_text().casefold()
    for name in _real_client_names():
        assert name.casefold() not in text


def test_kb_chunks_are_deterministic_across_three_runs() -> None:
    runs = [_kb_chunks() for _ in range(3)]
    assert runs[0] == runs[1] == runs[2]


def test_kb_chunks_stay_within_max_size() -> None:
    chunks = _kb_chunks()
    assert all(len(c.text) <= 900 for c in chunks)
    assert len(chunks) > 0


def test_retrieval_questions_cover_evals_1_2_5_9_10() -> None:
    questions = _questions()
    assert {q["eval"] for q in questions} == {1, 2, 5, 9, 10}


def test_every_match_expected_question_resolves_to_a_real_heading() -> None:
    chunks = _kb_chunks()
    headings = {c.heading for c in chunks}
    for question in _questions():
        assert question["expected_heading"] in headings


def test_eval_1_sunday_is_closed_in_the_kb() -> None:
    chunks = _kb_chunks()
    hours = next(c for c in chunks if c.heading == "Hours")
    assert "Sunday: Closed" in _normalize(hours.text)


def test_eval_2_beard_trim_is_fifteen_dollars_in_the_kb() -> None:
    chunks = _kb_chunks()
    pricing = next(c for c in chunks if c.heading == "Services & Pricing")
    assert "Beard trim — $15" in _normalize(pricing.text)


def test_eval_5_tattoos_are_not_offered_in_the_kb() -> None:
    chunks = _kb_chunks()
    not_offered = next(c for c in chunks if c.heading == "What We Don't Offer")
    assert "tattoos" in _normalize(not_offered.text)


def test_every_question_with_expect_match_has_its_snippet_in_the_expected_heading() -> None:
    chunks = _kb_chunks()
    for question in _questions():
        if not question["expect_match"]:
            continue
        section_text = _normalize(
            " ".join(c.text for c in chunks if c.heading == question["expected_heading"])
        )
        expected_snippet = question["expected_snippet"]
        assert isinstance(expected_snippet, str)
        assert _normalize(expected_snippet) in section_text
