"""Transcripciones de prueba del resumen (`tests/resumen/`): formato y lista de lo esperado."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any, cast

import pytest

from meeting_copilot.adapters.storage.markdown_archive import parse
from meeting_copilot.core.model import Meeting

FOLDER = Path(__file__).parent / "resumen"
NAMES = ("corta", "media", "larga")
WORDS_PER_MINUTE = 100
"""Como mínimo: se habla a unas 130-150 palabras por minuto, con pausas."""


def meeting(name: str) -> Meeting:
    return parse((FOLDER / f"{name}.md").read_text(encoding="utf-8"))


def expected(name: str) -> dict[str, Any]:
    return tomllib.loads((FOLDER / f"{name}.toml").read_text(encoding="utf-8"))


def items(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = data.get(key, [])
    return cast(list[dict[str, Any]], value) if isinstance(value, list) else []


@pytest.mark.parametrize("name", NAMES)
def test_resumen_banco_formato(name: str) -> None:
    text = (FOLDER / f"{name}.md").read_text(encoding="utf-8")
    found = meeting(name)
    data = expected(name)
    minutes = int(data["minutos"])
    assert (found.label_me, found.label_others) == ("Yo", "Otros")
    header = dict(
        line.split(": ", 1) for line in text.split("---")[1].strip().splitlines() if ": " in line
    )
    assert int(header["phrases"]) == len(found.utterances)
    assert abs(found.duration_s - minutes * 60) <= minutes * 6  # ±10 %
    starts = [u.start for u in found.utterances]
    assert starts == sorted(starts)
    assert len(set(starts)) == len(starts)
    assert starts[-1] <= found.duration_s
    words = sum(len(u.text.split()) for u in found.utterances)
    assert words >= minutes * WORDS_PER_MINUTE, words
    phrase_lines = [line for line in text.splitlines() if line.startswith("- **[")]
    assert len(phrase_lines) == len(found.utterances)  # ninguna línea mal escrita se pierde


@pytest.mark.parametrize("name", NAMES)
def test_resumen_banco_lo_esperado(name: str) -> None:
    data = expected(name)
    minutes = int(data["minutos"])
    decisions = items(data, "decision")
    tasks = items(data, "tarea")
    assert len(decisions) >= 2 + minutes // 20
    assert len(tasks) >= 2 + minutes // 20
    assert items(data, "descartado")
    for entry in [*decisions, *tasks, *items(data, "descartado")]:
        assert str(entry["texto"]).strip()
