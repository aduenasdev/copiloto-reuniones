"""Vista en vivo y decisiones del panel (specs `panel` y `archivo-de-reuniones`)."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot
from tests.panel_kit import (
    MIC,
    SPEAKERS,
    Kit,
    cleanup,
    kit,
    make_panel,
    unfinished_voice,
    wait_phrases,
)
from tests.synth import silence, tone

from meeting_copilot.__main__ import parse
from meeting_copilot.adapters.audio.fake import FakeAudioDevices
from meeting_copilot.app.live_session import LiveSession
from meeting_copilot.bootstrap import PanelChoice
from meeting_copilot.core.errors import EngineUnavailableError
from meeting_copilot.core.model import (
    AudioLevel,
    Notice,
    NoticeCode,
    Settings,
    Speaker,
    Utterance,
)
from meeting_copilot.ui.bridge import SessionBridge
from meeting_copilot.ui.panel import Answer
from meeting_copilot.ui.transcript import Row, TranscriptModel, elapsed, wall_time

__all__ = ["kit"]  # el fixture se usa por su nombre

BEGIN = datetime(2026, 12, 6, 10, 30, tzinfo=timezone(timedelta(hours=1)))


# --- filas --------------------------------------------------------------------------------


def test_panel_frase_con_hora_de_reloj(qapp: QApplication) -> None:
    model = TranscriptModel()
    model.clear(BEGIN)
    model.add_utterance(Utterance(Speaker.OTROS, "Buenos días.", 12.4, 13.0))
    row = model.rows[0]
    assert wall_time(model.started_at, row.start) == "10:30:12"
    assert row == Row(Speaker.OTROS, 12.4, "Buenos días.")
    assert wall_time(None, 75) == "00:01:15"
    assert elapsed(3725) == "01:02:05"


def test_panel_filas_ordenadas_por_inicio(qapp: QApplication) -> None:
    model = TranscriptModel()
    model.add_utterance(Utterance(Speaker.YO, "segunda", 5.0, 6.0))
    model.add_utterance(Utterance(Speaker.OTROS, "primera", 1.0, 2.0))
    assert [r.text for r in model.rows] == ["primera", "segunda"]


def test_panel_transcribiendo_se_cambia_por_la_frase(qapp: QApplication) -> None:
    model = TranscriptModel()
    model.add_pending(Speaker.OTROS, 3.0, 6.2)
    assert model.rows[0].pending
    assert model.phrases == 0
    model.add_utterance(Utterance(Speaker.OTROS, "hola", 3.0, 9.2))
    model.settle(Speaker.OTROS, 3.0)
    assert [(r.text, r.pending) for r in model.rows] == [("hola", False)]


def test_panel_transcribiendo_sin_texto_desaparece(qapp: QApplication) -> None:
    model = TranscriptModel()
    model.add_pending(Speaker.YO, 1.0, 0.5)
    model.add_pending(Speaker.OTROS, 1.0, 0.5)
    model.settle(Speaker.YO, 1.0)
    assert [r.speaker for r in model.rows] == [Speaker.OTROS]
    model.settle(Speaker.YO, 99.0)  # nada que quitar
    assert model.rowCount() == 1
    assert model.data(model.index(5)) is None
    assert model.data(model.index(0)) == ""


def test_panel_transcribiendo_se_ve_en_la_vista(kit: Kit, qtbot: QtBot) -> None:
    window = kit.panel.window
    window.show()
    kit.panel.bridge.on_pending(Speaker.OTROS, 2.0, 6.2)
    qtbot.waitUntil(lambda: window.model.rowCount() == 1)
    delegate = window.view.itemDelegate()
    assert "transcribing… (6.2 s)" in delegate._text(window.model.rows[0])  # type: ignore[attr-defined]
    window.view.grab()  # se dibuja sin fallar
    kit.panel.bridge.on_settled(Speaker.OTROS, 2.0)
    qtbot.waitUntil(lambda: window.model.rowCount() == 0)


# --- empezar, parar y guardar ----------------------------------------------------------------


def test_panel_empezar_y_parar(kit: Kit, qtbot: QtBot) -> None:
    panel, window = kit.panel, kit.panel.window
    window.show()
    assert window.status.text() == "Stopped"
    panel.toggle()
    assert panel.listening
    assert window.status.text() == "Listening"
    assert window.status_dot.isVisible()
    assert window.timer_label.isVisible()
    assert window.start_button.text() == "Stop"
    wait_phrases(qtbot, kit)
    assert [r.speaker for r in window.model.rows] == [Speaker.YO, Speaker.OTROS]
    panel.tick()  # el cronómetro avanza
    assert window.timer_label.text().startswith("00:00:")
    kit.answers.queue = [Answer.DISCARD]
    panel.toggle()
    assert not panel.listening
    assert window.status.text() == "Stopped"
    assert not window.timer_label.isVisible()
    assert window.model.phrases == 2
    assert kit.files() == []


def test_panel_parar_y_cancelar_sigue_escuchando(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.start()
    wait_phrases(qtbot, kit)
    kit.answers.queue = [Answer.CANCEL]
    assert not kit.panel.stop()
    assert kit.panel.listening


def test_panel_parar_sin_frases_no_pregunta(kit: Kit) -> None:
    kit.panel.stop()  # parado: no hace nada
    kit.panel.start()
    kit.panel.meeting.session.stop()  # type: ignore[union-attr]
    kit.panel.stop()
    assert kit.answers.asked == 0


def test_panel_parar_y_guardar(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.window.title_edit.setText("Revisión de presupuesto")
    kit.panel.start()
    wait_phrases(qtbot, kit)
    kit.answers.queue = [Answer.SAVE]
    kit.panel.stop()
    [saved] = kit.files()
    assert saved.name.endswith(" Revisión de presupuesto.md")
    text = saved.read_text(encoding="utf-8")
    assert "label_me: Me\nlabel_others: Others\n" in text
    assert "] Me:** voz de 0.3 s" in text
    assert "] Others:** voz de 0.4 s" in text
    assert kit.panel.window.status_line.text().endswith("· saved")


def test_panel_guardar_en_marcha_y_otra_vez_un_solo_fichero(kit: Kit, qtbot: QtBot) -> None:
    panel = kit.panel
    assert not panel.save()  # sin reunión no hay nada que guardar
    panel.start()
    wait_phrases(qtbot, kit)
    assert panel.save()
    assert not panel.unsaved
    assert panel.save()
    panel.stop()  # ya guardada: no pregunta
    assert kit.answers.asked == 0
    assert len(kit.files()) == 1
    assert panel.window.title_edit.placeholderText() == "Untitled meeting"
    assert kit.files()[0].name.endswith(" Meeting.md")


def test_panel_guardar_que_falla_avisa(kit: Kit, qtbot: QtBot) -> None:
    kit.folder.parent.mkdir(parents=True, exist_ok=True)
    kit.folder.write_text("no es una carpeta", encoding="utf-8")
    kit.panel.start()
    wait_phrases(qtbot, kit)
    assert not kit.panel.save()
    assert any("could not be saved" in t for t in kit.panel.window.notices.texts)
    kit.answers.queue = [Answer.DISCARD]
    kit.panel.stop()


def test_panel_empezar_otra_pregunta(kit: Kit, qtbot: QtBot) -> None:
    panel = kit.panel
    panel.start()
    wait_phrases(qtbot, kit)
    kit.answers.queue = [Answer.DISCARD]
    panel.stop()
    panel.start()  # ya contestó «No guardar»: no vuelve a preguntar
    assert kit.answers.asked == 1
    wait_phrases(qtbot, kit)
    panel.meeting.session.stop()  # type: ignore[union-attr]
    kit.answers.queue = [Answer.CANCEL]
    panel.start()
    assert kit.answers.asked == 2
    kit.answers.queue = [Answer.SAVE]
    panel.start()
    assert len(kit.files()) == 1
    assert panel.listening


def test_panel_microfono_desconectado_no_empieza(
    qapp: QApplication, qtbot: QtBot, tmp_path: Path
) -> None:
    settings = Settings("Micrófono de ayer", "Altavoces Realtek", "fake", "fake", tmp_path)
    kit = make_panel(qapp, tmp_path, settings=settings)
    try:
        kit.panel.start()
        assert not kit.panel.listening
        [text] = kit.panel.window.notices.texts
        assert "Micrófono de ayer" in text
        assert "Settings" in text
    finally:
        cleanup(kit)


# --- salir y cerrar --------------------------------------------------------------------------


def test_panel_salir_sin_frases(kit: Kit) -> None:
    kit.panel.quit()
    assert kit.answers.asked == 0
    assert kit.quits == 1


def test_panel_salir_con_todo_guardado_para_la_sesion(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.start()
    wait_phrases(qtbot, kit)
    kit.panel.save()
    session = kit.panel.meeting.session  # type: ignore[union-attr]
    kit.panel.quit()
    assert kit.answers.asked == 0
    assert kit.quits == 1
    assert not session.running


def test_panel_salir_cancelar(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.start()
    wait_phrases(qtbot, kit)
    kit.answers.queue = [Answer.CANCEL]
    kit.panel.quit()
    assert kit.quits == 0
    assert kit.panel.listening


@pytest.fixture
def talking(qapp: QApplication, qtbot: QtBot, tmp_path: Path) -> Iterator[Kit]:
    """Panel con una reunión en marcha y voz sin terminar: 0 frases hasta que se para."""
    made = make_panel(qapp, tmp_path / "reuniones", devices=unfinished_voice())
    qtbot.addWidget(made.panel.window)
    made.panel.start()
    assert made.panel.phrases == 0
    yield made
    cleanup(made)


def test_panel_salir_mientras_alguien_habla_pregunta_y_guarda(talking: Kit) -> None:
    talking.answers.queue = [Answer.SAVE]
    talking.panel.quit()
    assert talking.answers.asked == 1
    assert talking.quits == 1
    [saved] = talking.files()
    assert saved.read_text(encoding="utf-8").count("- **[") == 2


def test_panel_salir_mientras_alguien_habla_y_cancelar(talking: Kit) -> None:
    talking.panel.quit()  # Cancelar, la respuesta por defecto del kit
    assert talking.answers.asked == 1
    assert talking.quits == 0
    assert not talking.panel.listening
    assert talking.panel.phrases == 2
    assert talking.panel.window.settings_button.isEnabled()
    assert talking.panel.window.start_button.text() == talking.panel.t.start


def test_panel_salir_con_guardar_fallido_queda_parado(
    talking: Kit, monkeypatch: pytest.MonkeyPatch
) -> None:
    talking.answers.queue = [Answer.SAVE]
    monkeypatch.setattr(talking.panel, "save", lambda: False)
    talking.panel.quit()
    assert talking.quits == 0
    assert talking.panel.window.settings_button.isEnabled()


def test_panel_parar_y_guardar_con_voz_sin_terminar(
    qapp: QApplication, qtbot: QtBot, tmp_path: Path
) -> None:
    devices = FakeAudioDevices(
        {MIC: [tone(0.3), silence(0.2), tone(0.3)], SPEAKERS: [silence(0.2)]}
    )
    made = make_panel(qapp, tmp_path / "reuniones", devices=devices)
    try:
        made.panel.start()
        wait_phrases(qtbot, made, 1)
        made.answers.queue = [Answer.SAVE]
        made.panel.stop()
        [saved] = made.files()
        assert saved.read_text(encoding="utf-8").count("- **[") == 2
    finally:
        cleanup(made)


def test_panel_salir_y_guardar(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.start()
    wait_phrases(qtbot, kit)
    kit.answers.queue = [Answer.SAVE]
    kit.panel.open_settings()  # bloqueada mientras escucha: solo avisa
    kit.panel.quit()
    assert kit.quits == 1
    assert not kit.panel.listening
    [saved] = kit.files()
    assert saved.read_text(encoding="utf-8").count("- **[") == 2


def test_panel_cerrar_va_a_la_bandeja(kit: Kit, qtbot: QtBot) -> None:
    window = kit.panel.window
    kit.panel.show_window()
    kit.panel.start()
    window.close()
    assert not window.isVisible()
    assert kit.panel.listening
    wait_phrases(qtbot, kit)  # sigue añadiendo frases escondida
    window.close()
    assert kit.panel.tray.messages.count(kit.panel.t.notify_hidden) == 1
    assert kit.quits == 0


def test_panel_sin_bandeja_cerrar_sale(qapp: QApplication, tmp_path: Path) -> None:
    kit = make_panel(qapp, tmp_path, tray=False)
    try:
        kit.panel.show_window()
        kit.panel.window.close()
        assert kit.quits == 1
    finally:
        cleanup(kit)


# --- avisos, desplazamiento y configuración --------------------------------------------------


def test_panel_aviso_de_silencio_se_quita_con_sonido(kit: Kit, qtbot: QtBot) -> None:
    band = kit.panel.window.notices
    silent = Notice(NoticeCode.SOURCE_SILENT, {"speaker": "otros"})
    kit.panel.bridge.on_warning(silent)
    kit.panel.bridge.on_warning(silent)  # repetido: una sola fila
    kit.panel.bridge.on_error(Notice(NoticeCode.COMPONENT_FAILED, {"component": "recognizer"}))
    qtbot.waitUntil(lambda: len(band.texts) == 2)
    assert band.texts[0].startswith("Others only delivers absolute silence")
    kit.panel.bridge.on_level(AudioLevel(Speaker.YO, 0.2))  # otra fuente: no lo quita
    kit.panel.bridge.on_level(AudioLevel(Speaker.OTROS, 0.0))
    qtbot.wait(20)
    assert len(band.texts) == 2
    kit.panel.bridge.on_level(AudioLevel(Speaker.OTROS, 0.1))
    qtbot.waitUntil(lambda: len(band.texts) == 1)
    assert band.texts[0].startswith("The speech engine failed")
    assert kit.panel.window.others_meter.value > 0


def test_panel_avisos_con_la_ventana_escondida_notifican(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.bridge.on_warning(Notice(NoticeCode.SOURCE_SILENT, {"speaker": "yo"}))
    qtbot.waitUntil(lambda: kit.panel.t.notify_warning in kit.panel.tray.messages)


def test_panel_desplazamiento_automatico(kit: Kit, qtbot: QtBot) -> None:
    window = kit.panel.window
    window.resize(500, 300)
    window.show()
    for i in range(80):
        window.add_utterance(Utterance(Speaker.OTROS, f"frase {i}", float(i), float(i)))
    qtbot.waitUntil(lambda: window.view.verticalScrollBar().maximum() > 0)
    window.scroll_to_end()
    bar = window.view.verticalScrollBar()
    window.add_utterance(Utterance(Speaker.YO, "abajo", 100.0, 101.0))
    qtbot.waitUntil(lambda: bar.value() == bar.maximum())
    assert window.new_phrases.isHidden()
    bar.setValue(0)
    window.add_utterance(Utterance(Speaker.YO, "leyendo arriba", 200.0, 201.0))
    qtbot.wait(20)
    assert bar.value() == 0
    assert not window.new_phrases.isHidden()
    assert window.new_phrases.text() == "New phrases"
    window.new_phrases.click()
    qtbot.waitUntil(lambda: bar.value() == bar.maximum())
    assert window.new_phrases.isHidden()


def test_panel_nuevas_frases_se_quita_si_el_trozo_queda_sin_texto(kit: Kit, qtbot: QtBot) -> None:
    window = kit.panel.window
    window.resize(500, 300)
    window.show()
    for i in range(80):
        window.add_utterance(Utterance(Speaker.OTROS, f"frase {i}", float(i), float(i)))
    qtbot.waitUntil(lambda: window.view.verticalScrollBar().maximum() > 0)
    window.view.verticalScrollBar().setValue(0)
    window.add_pending(Speaker.YO, 200.0, 1.5)
    assert not window.new_phrases.isHidden()
    window.settle(Speaker.YO, 200.0)
    assert window.new_phrases.isHidden()
    # El flujo normal: pendiente, su frase y `settled` con la misma clave. La frase sigue sin ver.
    window.add_pending(Speaker.OTROS, 250.0, 2.0)
    window.add_utterance(Utterance(Speaker.OTROS, "sin ver", 250.0, 252.0))
    window.settle(Speaker.OTROS, 250.0)
    assert not window.new_phrases.isHidden()
    window.scroll_to_end()
    window.view.verticalScrollBar().setValue(0)
    # Con una frase nueva sin ver, el aviso sigue aunque otro trozo se quede sin texto.
    window.add_utterance(Utterance(Speaker.OTROS, "nueva", 300.0, 301.0))
    window.add_pending(Speaker.YO, 400.0, 1.0)
    window.settle(Speaker.YO, 400.0)
    assert not window.new_phrases.isHidden()
    window.scroll_to_end()
    assert window.new_phrases.isHidden()


def test_panel_siempre_encima(kit: Kit) -> None:
    window = kit.panel.window
    kit.panel.show_window()
    assert window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    settings = kit.panel.settings
    from dataclasses import replace  # noqa: PLC0415

    kit.panel.apply_settings(replace(settings, always_on_top=False))
    assert not window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert window.isVisible()
    assert kit.store.settings is not None
    assert not kit.store.settings.always_on_top


def test_panel_configuracion_rota_avisa(qapp: QApplication, tmp_path: Path) -> None:
    from meeting_copilot.adapters.settings.fake import InMemorySettings  # noqa: PLC0415

    kit = make_panel(qapp, tmp_path, store=InMemorySettings(broken=True))
    try:
        assert kit.panel.settings.microphone == "Micrófono Realtek"
        assert kit.panel.window.notices.texts == [
            "The settings could not be read: using the defaults."
        ]
    finally:
        cleanup(kit)


def test_panel_abrir_desde_bootstrap() -> None:
    assert parse([]) == PanelChoice()
    assert parse(["--falso"]) == PanelChoice(audio="fake", settings="memoria", archive="memoria")


# --- puente entre hilos ----------------------------------------------------------------------


def test_bridge_frase_desde_otro_hilo_llega_al_de_la_interfaz(
    qapp: QApplication, qtbot: QtBot
) -> None:
    bridge = SessionBridge()
    seen: list[bool] = []

    def on_utterance(_utterance: object) -> None:
        seen.append(QThread.currentThread() is qapp.thread())

    bridge.utterance.connect(on_utterance)
    worker = threading.Thread(
        target=bridge.on_utterance, args=(Utterance(Speaker.YO, "hola", 0.0, 1.0),)
    )
    worker.start()
    worker.join()
    qtbot.waitUntil(lambda: seen == [True])


def test_panel_frase_rezagada_de_la_reunion_anterior_se_descarta(kit: Kit, qtbot: QtBot) -> None:
    panel = kit.panel
    panel.start()
    wait_phrases(qtbot, kit)
    old_bridge = panel.bridge
    kit.answers.queue = [Answer.DISCARD]
    panel.stop()
    panel.start()
    wait_phrases(qtbot, kit)
    assert panel.bridge is not old_bridge
    before = panel.window.model.rowCount()
    panel.show_utterance(Utterance(Speaker.OTROS, "rezagada", 99.0, 100.0))
    assert panel.window.model.rowCount() == before + 1
    stale = SessionBridge()
    stale.utterance.connect(panel.show_utterance)
    stale.on_utterance(Utterance(Speaker.OTROS, "de la anterior", 1.0, 2.0))
    qtbot.wait(20)
    assert panel.window.model.rowCount() == before + 1


def test_panel_configuracion_que_no_se_puede_guardar_avisa(
    kit: Kit, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_settings: Settings) -> None:
        raise PermissionError

    monkeypatch.setattr(kit.store, "save", broken)
    kit.panel.apply_settings(kit.panel.settings)
    assert kit.panel.window.notices.texts == [
        "The settings could not be saved (PermissionError): they apply until you quit."
    ]


def test_panel_empezar_con_motor_que_falla_al_arrancar_avisa(
    kit: Kit, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_start(_session: object) -> None:
        notice = Notice(NoticeCode.MODEL_MISSING, {"name": "Silero VAD", "command": "x"})
        raise EngineUnavailableError("falta", notice)

    monkeypatch.setattr(LiveSession, "start", failing_start)
    kit.panel.start()
    assert not kit.panel.listening
    assert any("Silero VAD" in t for t in kit.panel.window.notices.texts)
