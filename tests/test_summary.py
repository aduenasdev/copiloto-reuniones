"""Caso de uso del resumen (spec `resumen`), con un modelo de texto inventado."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Generator, Sequence

import pytest

from meeting_copilot.app.summary import (
    Labels,
    Progress,
    Summarizer,
    estimate_tokens,
    split_parts,
    transcript_lines,
)
from meeting_copilot.core.model import (
    ChatMessage,
    EngineInfo,
    Notice,
    NoticeCode,
    Role,
    Speaker,
    Transcript,
    Utterance,
)

LABELS = Labels("Yo", "Otros")
SUMMARY = "### Decisiones\n- Subir el precio\n### Tareas\n- Ninguna\n### Temas\n- Precios"


class Scripted:
    """Modelo inventado: entrega `reply` a trozos y apunta cada petición."""

    def __init__(
        self,
        reply: str = SUMMARY,
        *,
        fail: Exception | None = None,
        gate: threading.Event | None = None,
    ) -> None:
        self.reply = reply
        self.fail = fail
        self.gate = gate
        self.requests: list[list[ChatMessage]] = []
        self.closed = 0
        self.aborted = 0

    def abort(self) -> None:
        """Como el de Ollama: la lectura que espera vuelve en seguida y la respuesta se corta."""
        self.aborted += 1
        self.fail = ConnectionAbortedError()
        if self.gate is not None:
            self.gate.set()

    def info(self) -> EngineInfo:
        return EngineInfo(name="Inventado", license="MIT")

    def stream(self, messages: Sequence[ChatMessage]) -> Generator[str, None, None]:
        self.requests.append(list(messages))
        try:
            for index, word in enumerate(self.reply.split(" ")):
                if self.fail is not None and index == 1:
                    raise self.fail
                if self.gate is not None and index == 1:
                    self.gate.wait(5)
                yield word if index == 0 else f" {word}"
        finally:
            self.closed += 1


class Recorder:
    def __init__(self) -> None:
        self.events: list[tuple[str, object]] = []
        self.done = threading.Event()

    def on_summary_progress(self, progress: Progress) -> None:
        self.events.append(("progress", progress))

    def on_summary_text(self, text: str) -> None:
        self.events.append(("text", text))

    def on_summary_done(self, summary: str) -> None:
        self.events.append(("done", summary))
        self.done.set()

    def on_summary_failed(self, notice: Notice) -> None:
        self.events.append(("failed", notice))
        self.done.set()

    def of(self, kind: str) -> list[object]:
        return [value for name, value in self.events if name == kind]


def transcript(*texts: str, speaker: Speaker = Speaker.OTROS) -> Transcript:
    result = Transcript()
    for index, text in enumerate(texts):
        result.add(Utterance(speaker, text, index * 5.0, index * 5.0 + 4.0))
    return result


def run(generator: Scripted, meeting: Transcript, **sizes: int) -> Recorder:
    recorder = Recorder()
    summarizer = Summarizer(generator, recorder, **sizes)
    summarizer.start(meeting, LABELS)
    summarizer.wait(5)
    return recorder


# ------------------------------------------------------------------ piezas


def test_lineas_de_la_transcripcion() -> None:
    meeting = Transcript()
    meeting.add(Utterance(Speaker.YO, "Hola  a\ntodos", 3725.4, 3727.0))
    meeting.add(Utterance(Speaker.OTROS, "Buenas", 3728.0, 3729.0))
    assert transcript_lines(meeting.utterances, Labels("Me", "Others")) == [
        "[01:02:05] Me: Hola a todos",
        "[01:02:08] Others: Buenas",
    ]


def test_estimacion_de_tokens() -> None:
    assert estimate_tokens("") == 1
    assert estimate_tokens("a" * 35) == 11


def test_partes_sin_partir_frases_y_sin_perder_ninguna() -> None:
    lines = [f"[00:00:{i:02d}] Otros: " + "palabra " * 20 for i in range(30)]
    parts = split_parts(lines, budget=200)
    assert len(parts) > 1
    assert [line for part in parts for line in part] == lines
    assert all(sum(estimate_tokens(line) for line in part) <= 200 for part in parts)


def test_frase_mas_larga_que_una_parte_va_sola() -> None:
    long_line = "x" * 1000
    assert split_parts(["a", long_line, "b"], budget=50) == [["a"], [long_line], ["b"]]


# ------------------------------------------------------------------ de una vez


def test_resumen_de_una_vez() -> None:
    model = Scripted()
    recorder = run(model, transcript("Subimos el precio.", "De acuerdo."))
    assert recorder.of("progress") == [Progress(1, 1)]
    assert "".join(str(t) for t in recorder.of("text")) == SUMMARY
    assert recorder.of("done") == [SUMMARY]
    (request,) = model.requests
    system, user = request
    assert system.role is Role.SYSTEM
    assert "«Yo»" in system.content
    assert "### Decisiones" in system.content
    assert user.role is Role.USER
    assert user.content == "[00:00:00] Otros: Subimos el precio.\n[00:00:05] Otros: De acuerdo."
    assert model.closed == 1


def test_fallo_del_modelo_avisa_y_no_lleva_texto(caplog: pytest.LogCaptureFixture) -> None:
    model = Scripted(fail=ConnectionResetError("presupuesto secreto"))
    with caplog.at_level(logging.DEBUG):
        recorder = run(model, transcript("presupuesto secreto"))
    (notice,) = recorder.of("failed")
    assert notice == Notice(NoticeCode.SUMMARY_FAILED, {"error": "ConnectionResetError"})
    assert recorder.of("done") == []
    assert "secreto" not in " ".join(r.getMessage() for r in caplog.records)
    assert model.closed == 1


def test_cancelar_a_mitad() -> None:
    gate = threading.Event()
    model = Scripted(gate=gate)
    recorder = Recorder()
    summarizer = Summarizer(model, recorder)
    summarizer.start(transcript("hola"), LABELS)
    summarizer.cancel()
    gate.set()
    summarizer.wait(5)
    assert not summarizer.running
    assert recorder.of("done") == []
    assert recorder.of("failed") == []
    assert len(recorder.of("text")) <= 1
    assert model.closed == 1


def test_cancelar_corta_el_modelo_aunque_no_llegue_ningun_trozo() -> None:
    gate = threading.Event()
    model = Scripted(gate=gate)
    recorder = Recorder()
    summarizer = Summarizer(model, recorder)
    summarizer.start(transcript("hola"), LABELS)
    while not model.requests:
        time.sleep(0.01)
    summarizer.cancel()  # sin abrir la puerta: la abre `abort`
    summarizer.wait(5)
    assert not summarizer.running
    assert model.aborted == 1
    assert recorder.of("failed") == []  # la respuesta cortada no es un fallo
    assert recorder.of("done") == []


def test_cortar_el_modelo_que_falla_no_tumba_a_nadie(caplog: pytest.LogCaptureFixture) -> None:
    class Stubborn(Scripted):
        def abort(self) -> None:
            raise OSError

    summarizer = Summarizer(Stubborn(), Recorder())
    with caplog.at_level(logging.WARNING):
        summarizer.cancel()
    assert "OSError" in caplog.text


def test_respuesta_vacia_es_un_fallo() -> None:
    recorder = run(Scripted(reply="  "), transcript("hola"))
    assert recorder.of("failed") == [Notice(NoticeCode.SUMMARY_FAILED, {"error": "EmptySummary"})]
    assert recorder.of("done") == []


def test_quien_escucha_falla_y_el_resumen_sigue() -> None:
    class Broken(Recorder):
        def on_summary_text(self, text: str) -> None:
            raise RuntimeError

    recorder = Broken()
    summarizer = Summarizer(Scripted(), recorder)
    summarizer.start(transcript("hola"), LABELS)
    summarizer.wait(5)
    assert recorder.of("done") == [SUMMARY]


def test_modelo_del_resumen() -> None:
    assert Summarizer(Scripted(), Recorder()).model == "Inventado"


# ------------------------------------------------------------------ por partes


def test_tres_partes_y_unir() -> None:
    texts = [f"Frase número {i} con bastantes palabras para ocupar sitio." for i in range(60)]
    model = Scripted(reply="parcial")
    recorder = run(model, transcript(*texts), single_tokens=600, part_tokens=300)
    progress = recorder.of("progress")
    parts = len(model.requests) - 1
    assert parts >= 2
    assert progress == [
        *(Progress(n, parts) for n in range(1, parts + 1)),
        Progress(parts, parts, joining=True),
    ]
    # Entre todas las partes van todas las frases, una vez cada una.
    sent = [line for request in model.requests[:-1] for line in request[1].content.split("\n")]
    assert sent == transcript_lines(transcript(*texts).utterances, LABELS)
    assert f"parte 1 de {parts}" in model.requests[0][0].content
    join_system, join_user = model.requests[-1]
    assert "Júntalos" in join_system.content
    assert join_user.content.startswith("Parte 1:\nparcial")
    # Solo el resumen final se ve a trozos.
    assert recorder.of("text") == ["parcial"]
    assert recorder.of("done") == ["parcial"]
