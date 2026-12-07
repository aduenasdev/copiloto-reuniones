"""Resumen al parar en el panel (specs `resumen`, `panel` y `archivo-de-reuniones`)."""

from __future__ import annotations

import threading
from collections.abc import Generator, Iterator, Sequence
from dataclasses import replace

import pytest
from pytestqt.qtbot import QtBot
from tests.panel_kit import Kit, kit, wait_phrases

from meeting_copilot.adapters.storage.markdown_archive import MarkdownArchive
from meeting_copilot.app.session_setup import SessionSetup
from meeting_copilot.app.summary import Progress
from meeting_copilot.bootstrap import TEXT_MODEL_NAME
from meeting_copilot.core.model import ChatMessage, EngineInfo, Settings
from meeting_copilot.core.ports import TextGenerator
from meeting_copilot.ui.i18n import LANGUAGES
from meeting_copilot.ui.panel import Answer, summary_progress

__all__ = ["kit"]  # el fixture se usa por su nombre

FAKE_REPLY = "De acuerdo, lo reviso y te digo."
EN = LANGUAGES["en"]


class Gated:
    """Modelo inventado que entrega la primera palabra y espera a `gate` para seguir.

    `abort` hace lo que el de Ollama: la lectura que espera vuelve en seguida, con un error.
    """

    def __init__(self, reply: str = "### Decisiones - Subir el precio", fail: bool = False) -> None:
        self.reply = reply
        self.fail = fail
        self.gate = threading.Event()
        self.first = threading.Event()
        self.closed = threading.Event()
        self.aborted = False

    def abort(self) -> None:
        self.aborted = True
        self.gate.set()

    def info(self) -> EngineInfo:
        return EngineInfo(name="Inventado", license="MIT")

    def stream(self, messages: Sequence[ChatMessage]) -> Generator[str, None, None]:
        try:
            for index, word in enumerate(self.reply.split(" ")):
                if index == 1:
                    self.first.set()
                    self.gate.wait(5)
                    if self.aborted:
                        raise ConnectionAbortedError
                    if self.fail:
                        raise ConnectionResetError
                yield word if index == 0 else f" {word}"
        finally:
            self.closed.set()


@pytest.fixture
def gated(monkeypatch: pytest.MonkeyPatch) -> Iterator[Gated]:
    model = Gated()

    def text_generator(self: SessionSetup, settings: Settings) -> TextGenerator | None:
        return model

    monkeypatch.setattr(SessionSetup, "text_generator", text_generator)
    yield model
    model.gate.set()


def with_generator(kit: Kit, name: str) -> None:
    kit.panel.apply_settings(replace(kit.panel.settings, generator=name))


def stop_after_phrases(kit: Kit, qtbot: QtBot, answer: Answer = Answer.SAVE) -> None:
    kit.panel.start()
    wait_phrases(qtbot, kit)
    kit.answers.queue = [answer]
    kit.panel.stop()


# --- de principio a fin --------------------------------------------------------------------


def test_resumen_parar_con_modelo_falso(
    kit: Kit, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    with_generator(kit, "fake")
    zone = kit.panel.window.summary
    assert zone.isHidden()
    pieces: list[str] = []
    append = zone.append

    def recording(piece: str) -> None:
        pieces.append(piece)
        append(piece)

    monkeypatch.setattr(zone, "append", recording)
    stop_after_phrases(kit, qtbot, Answer.SAVE)
    assert not zone.isHidden()
    qtbot.waitUntil(lambda: zone.status_text == "Done", timeout=5000)
    assert len(pieces) == len(FAKE_REPLY.split())  # se escribe en vivo, trozo a trozo
    assert zone.text == FAKE_REPLY
    assert not zone.working
    assert kit.panel.meeting is not None
    assert kit.panel.meeting.summary == FAKE_REPLY
    assert kit.panel.meeting.summary_model == "Falso"
    # Guardada al parar, el resumen llega después: queda sin guardar, y no se guarda solo.
    assert kit.panel.unsaved
    (path,) = kit.files()
    assert "## Summary" not in path.read_text(encoding="utf-8")
    assert kit.panel.save()
    text = path.read_text(encoding="utf-8")
    assert "## Summary\n\nDe acuerdo, lo reviso y te digo.\n\n## Transcript\n" in text
    assert "summary_model: Falso" in text
    assert not kit.panel.unsaved
    assert MarkdownArchive().load(path).summary == FAKE_REPLY


def test_resumen_ninguno_no_llama_a_nadie(kit: Kit, qtbot: QtBot) -> None:
    stop_after_phrases(kit, qtbot)
    assert kit.panel.window.summary.isHidden()
    assert kit.panel.meeting is not None
    assert kit.panel.meeting.summarizer is None


def test_resumen_sin_frases_no_empieza(kit: Kit, gated: Gated) -> None:
    with_generator(kit, "fake")
    kit.panel.start()
    kit.panel.stop()
    assert kit.panel.window.summary.isHidden()
    assert not gated.first.is_set()


def test_resumen_ollama_cerrado_avisa_al_parar(kit: Kit, qtbot: QtBot) -> None:
    with_generator(kit, TEXT_MODEL_NAME)
    kit.panel.start()  # un modelo de texto que falta no impide empezar
    assert kit.panel.listening
    wait_phrases(qtbot, kit)
    kit.answers.queue = [Answer.SAVE]
    kit.panel.stop()
    assert kit.panel.window.summary.isHidden()
    assert any("Ollama" in text for text in kit.panel.window.notices.texts)


# --- cancelar ------------------------------------------------------------------------------


def test_resumen_cancelar_a_mano(kit: Kit, qtbot: QtBot, gated: Gated) -> None:
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot)
    zone = kit.panel.window.summary
    assert gated.first.wait(5)
    assert kit.panel.summarizing
    assert zone.working
    zone.cancel_button.click()
    assert gated.aborted  # el modelo deja de generar sin esperar al siguiente trozo
    assert gated.closed.wait(5)
    qtbot.wait(50)  # lo que quedara en cola del hilo del resumen
    assert zone.status_text == "Cancelled"
    assert zone.text in {"", "###"}
    assert not zone.working
    assert kit.panel.meeting is not None
    assert kit.panel.meeting.summary == ""


def test_resumen_otra_reunion_lo_cancela(kit: Kit, qtbot: QtBot, gated: Gated) -> None:
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot)
    assert gated.first.wait(5)
    previous = kit.panel.meeting
    assert previous is not None
    summarizer = previous.summarizer
    assert summarizer is not None
    kit.panel.start()
    gated.gate.set()
    summarizer.wait(5)
    assert not summarizer.running
    assert gated.closed.is_set()
    assert kit.panel.window.summary.isHidden()
    assert kit.panel.listening


def test_resumen_que_llega_tras_guardar_pregunta_al_empezar(
    kit: Kit, qtbot: QtBot, gated: Gated
) -> None:
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot, Answer.SAVE)
    assert gated.first.wait(5)
    (path,) = kit.files()
    before = path.read_text(encoding="utf-8")
    gated.gate.set()
    qtbot.waitUntil(lambda: kit.panel.window.summary.status_text == "Done", timeout=5000)
    assert path.read_text(encoding="utf-8") == before
    asked = kit.answers.asked
    kit.answers.queue = [Answer.CANCEL]
    kit.panel.start()
    assert kit.answers.asked == asked + 1
    assert not kit.panel.listening


# --- fallo ---------------------------------------------------------------------------------


def test_resumen_fallo_avisa_y_se_puede_guardar(kit: Kit, qtbot: QtBot, gated: Gated) -> None:
    gated.fail = True
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot)
    gated.gate.set()
    zone = kit.panel.window.summary
    qtbot.waitUntil(lambda: "ConnectionResetError" in zone.status_text, timeout=5000)
    assert zone.status_text == EN.notice_summary_failed.format(error="ConnectionResetError")
    assert not zone.working
    assert kit.panel.save()
    (path,) = kit.files()
    assert "## Summary" not in path.read_text(encoding="utf-8")


def test_resumen_vacio_es_un_fallo(kit: Kit, qtbot: QtBot, gated: Gated) -> None:
    gated.reply = "   "
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot)
    gated.gate.set()
    zone = kit.panel.window.summary
    qtbot.waitUntil(lambda: "EmptySummary" in zone.status_text, timeout=5000)
    assert kit.panel.meeting is not None
    assert kit.panel.meeting.summary == ""


def test_resumen_no_guardar_no_resume(kit: Kit, qtbot: QtBot, gated: Gated) -> None:
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot, Answer.DISCARD)
    assert kit.panel.window.summary.isHidden()
    assert not gated.first.wait(0.2)


def test_resumen_se_conserva_si_la_otra_reunion_no_empieza(
    kit: Kit, qtbot: QtBot, gated: Gated
) -> None:
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot)
    assert gated.first.wait(5)
    kit.panel.apply_settings(replace(kit.panel.settings, microphone="No existe"))
    kit.panel.start()
    assert not kit.panel.listening
    assert kit.panel.summarizing
    assert not gated.aborted
    gated.gate.set()
    qtbot.waitUntil(lambda: kit.panel.window.summary.status_text == "Done", timeout=5000)


# --- zona y bandeja ------------------------------------------------------------------------


def test_resumen_plegar_y_cambiar_de_idioma(kit: Kit, qtbot: QtBot) -> None:
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot)
    zone = kit.panel.window.summary
    qtbot.waitUntil(lambda: zone.status_text == "Done", timeout=5000)
    assert zone.fold_button.toolTip() == "Collapse"
    zone.fold_button.click()
    assert zone.collapsed
    assert zone.body.isHidden()
    assert zone.fold_button.toolTip() == "Expand"
    kit.panel.apply_settings(replace(kit.panel.settings, language="es"))
    assert zone.status_text == "Listo"
    assert zone.title.text() == "RESUMEN"
    zone.fold_button.click()
    assert not zone.body.isHidden()


def test_resumen_con_la_ventana_escondida_notifica(kit: Kit, qtbot: QtBot) -> None:
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot)
    kit.panel.window.hide()
    qtbot.waitUntil(lambda: EN.notify_summary_done in kit.panel.tray.messages, timeout=5000)
    assert all(FAKE_REPLY not in message for message in kit.panel.tray.messages)


def test_resumen_que_falla_con_la_ventana_escondida_notifica(
    kit: Kit, qtbot: QtBot, gated: Gated
) -> None:
    gated.fail = True
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot)
    kit.panel.window.hide()
    gated.gate.set()
    qtbot.waitUntil(lambda: EN.notify_summary_failed in kit.panel.tray.messages, timeout=5000)


def test_resumen_texto_del_progreso() -> None:
    assert summary_progress(EN, Progress(1, 1)) == "Summarizing…"
    assert summary_progress(EN, Progress(2, 3)) == "Summarizing, part 2 of 3…"
    assert summary_progress(EN, Progress(3, 3, joining=True)) == "Joining the parts…"


def test_reuniones_con_resumen_lo_muestra_encima(kit: Kit, qtbot: QtBot) -> None:
    with_generator(kit, "fake")
    stop_after_phrases(kit, qtbot)
    qtbot.waitUntil(lambda: kit.panel.window.summary.status_text == "Done", timeout=5000)
    assert kit.panel.save()
    kit.panel.open_meetings()
    dialog = kit.panel.meetings_dialog
    assert dialog is not None
    text = dialog.text.toPlainText()
    assert text.startswith(f"Summary\n\n{FAKE_REPLY}\n\nTranscript\n\n")
    assert text.count("\n") > 6  # y debajo, las frases
    dialog.reject()
