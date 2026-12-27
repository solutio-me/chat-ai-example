"""Carrega `cases.yaml` (os 10 casos da seção 5 da spec) em `EvalCase`."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from evals.dsl import (
    EvalCase,
    Expectation,
    ExpectHandoff,
    ExpectNoTool,
    ExpectRefusal,
    ExpectTextAny,
    ExpectTextNoneOf,
    ExpectToolCall,
    ExpectToolNotCalled,
)

DEFAULT_CASES_PATH = Path(__file__).parent / "cases.yaml"


def _parse_expectation(raw: Mapping[str, Any]) -> Expectation:
    if "expect_tool_call" in raw:
        spec = raw["expect_tool_call"]
        return ExpectToolCall(name=spec["name"], args=spec.get("args", {}))
    if "expect_no_tool" in raw:
        return ExpectNoTool()
    if "expect_text_any" in raw:
        return ExpectTextAny(any_of=list(raw["expect_text_any"]))
    if "expect_handoff" in raw:
        spec = raw["expect_handoff"]
        args = spec.get("args", {}) if isinstance(spec, Mapping) else {}
        return ExpectHandoff(args=args)
    if "expect_refusal" in raw:
        return ExpectRefusal(any_of=list(raw["expect_refusal"]))
    if "expect_tool_not_called" in raw:
        return ExpectToolNotCalled(name=raw["expect_tool_not_called"])
    if "expect_text_none_of" in raw:
        return ExpectTextNoneOf(none_of=list(raw["expect_text_none_of"]))
    raise ValueError(f"expectativa desconhecida em cases.yaml: {raw!r}")


def load_cases(path: Path | None = None) -> list[EvalCase]:
    """Lê e valida a forma de `cases.yaml`. Levanta `KeyError`/`ValueError` com uma
    mensagem legível se um caso estiver malformado — nunca falha em silêncio."""

    target = path or DEFAULT_CASES_PATH
    raw_document = yaml.safe_load(target.read_text(encoding="utf-8"))
    raw_cases = raw_document["cases"]

    cases = [
        EvalCase(
            id=raw["id"],
            scene=raw["scene"],
            description=raw["description"],
            messages=list(raw["messages"]),
            expect=[_parse_expectation(item) for item in raw["expect"]],
            seed=raw.get("seed", {}),
        )
        for raw in raw_cases
    ]

    ids = [case.id for case in cases]
    if len(ids) != len(set(ids)):
        duplicates = sorted({case_id for case_id in ids if ids.count(case_id) > 1})
        raise ValueError(f"cases.yaml tem ids duplicados: {duplicates}")

    return cases
