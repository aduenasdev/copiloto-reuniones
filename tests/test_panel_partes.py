"""Bandeja, configuración, reuniones, tema, iconos y rendimiento del panel (spec `panel`)."""

from __future__ import annotations

import statistics
import time
import uuid
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QDialog
from pytestqt.qtbot import QtBot
from tests.contracts.test_io import START, meeting
from tests.panel_kit import MIC, SPEAKERS, Kit, cleanup, kit, make_panel, wait_phrases

from meeting_copilot.adapters.storage.markdown_archive import MarkdownArchive
from meeting_copilot.core.model import (
    AudioDevice,
    DeviceKind,
    Notice,
    NoticeCode,
    Speaker,
    ThemeChoice,
    Utterance,
)
from meeting_copilot.ui import single_instance
from meeting_copilot.ui.icons import Icon, make_icon, svg
from meeting_copilot.ui.main_window import level_fraction
from meeting_copilot.ui.meetings_dialog import MeetingsDialog
from meeting_copilot.ui.panel import Answer
from meeting_copilot.ui.single_instance import SingleInstance, channel_name
from meeting_copilot.ui.theme import DAY, NIGHT, Palette, ThemeController, contrast, text_pairs
from meeting_copilot.ui.transcript import TranscriptModel, make_view

__all__ = ["kit"]

# --- bandeja ---------------------------------------------------------------------------------


def test_bandeja_menu_parado(kit: Kit) -> None:
    tray = kit.panel.tray
    assert tray.start_stop_action.text() == "Start"
    assert not tray.save_action.isEnabled()
    assert tray.settings_action.isEnabled()
    assert tray.icon.toolTip() == "Copilot: stopped"
    texts = [a.text() for a in tray.menu.actions() if not a.isSeparator()]
    assert texts == [
        "Show the panel",
        "Start",
        "Save",
        "Meetings…",
        "Settings…",
        "Open the meetings folder",
        "Quit",
    ]


def test_bandeja_menu_escuchando_con_frases(kit: Kit, qtbot: QtBot) -> None:
    tray = kit.panel.tray
    stopped_icon = tray.icon.icon().cacheKey()
    tray.start_stop_action.trigger()  # empezar desde el menú, con la ventana escondida
    wait_phrases(qtbot, kit)
    assert tray.listening
    assert tray.start_stop_action.text() == "Stop"
    assert tray.save_action.isEnabled()
    assert not tray.settings_action.isEnabled()
    assert tray.icon.icon().cacheKey() != stopped_icon
    assert tray.icon.toolTip().startswith("Copilot: listening 00:00:0")
    assert kit.panel.t.notify_started in tray.messages


def test_bandeja_guardar_notifica_sin_titulo(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.window.title_edit.setText("Revisión de presupuesto")
    kit.panel.start()
    wait_phrases(qtbot, kit)
    kit.panel.tray.save_action.trigger()
    assert kit.panel.tray.messages[-1] == "Meeting saved"
    assert all("Revisión" not in m and "voz" not in m for m in kit.panel.tray.messages)
    kit.answers.queue = [Answer.DISCARD]
    kit.panel.tray.start_stop_action.trigger()
    assert kit.panel.t.notify_stopped in kit.panel.tray.messages


def test_bandeja_mostrar_y_esconder(kit: Kit) -> None:
    tray = kit.panel.tray
    tray.toggle_clicked.emit()
    assert kit.panel.window.isVisible()
    tray.toggle_clicked.emit()
    assert not kit.panel.window.isVisible()
    tray.show_action.trigger()
    assert kit.panel.window.isVisible()
    tray.icon.messageClicked.emit()
    assert kit.panel.window.isVisible()


def test_bandeja_salir_desde_el_menu(kit: Kit) -> None:
    kit.panel.tray.quit_action.trigger()
    assert kit.quits == 1


def test_bandeja_una_sola_instancia(qapp: QApplication, qtbot: QtBot) -> None:
    name = f"meeting-copilot-test-{uuid.uuid4().hex}"
    first = SingleInstance(name)
    assert first.claim()
    second = SingleInstance(name)
    with qtbot.waitSignal(first.show_requested, timeout=3000):
        assert not second.claim()
    first.release()
    third = SingleInstance(name)
    assert third.claim()  # la primera ya no está: esta pasa a ser la primera
    third.release()
    assert channel_name("ana") != channel_name("luis")
    assert channel_name().startswith("meeting-copilot-")


def test_bandeja_dos_copias_a_la_vez_solo_una_es_la_primera(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La primera copia ya tiene el mutex pero aún no escucha: la segunda no se queda."""
    monkeypatch.setattr(single_instance, "SHOW_RETRY_S", 0.2)
    name = f"meeting-copilot-test-{uuid.uuid4().hex}"
    starting = single_instance._Mutex(name)  # pyright: ignore[reportPrivateUsage]
    assert starting.owner
    try:
        assert not SingleInstance(name).claim()
    finally:
        starting.close()
    alone = SingleInstance(name)
    assert alone.claim()
    alone.release()


# --- configuración ---------------------------------------------------------------------------


def test_config_dialog_selectores_desde_los_puertos(kit: Kit) -> None:
    kit.panel.open_settings()
    dialog = kit.panel.settings_dialog
    assert dialog is not None
    assert [dialog.microphone.itemData(i) for i in range(dialog.microphone.count())] == [MIC.name]
    assert dialog.microphone.currentText() == f"{MIC.name} (default)"
    assert dialog.output.currentData() == SPEAKERS.name
    assert dialog.detector.currentText() == "Fake"
    assert dialog.recognizer_state.text() == "ready"
    assert not hasattr(dialog, "generator")  # sin selector de modelo de texto
    assert [dialog.language.itemText(i) for i in range(dialog.language.count())] == [
        "Like the system",
        "English",
        "Español",
    ]
    assert dialog.save_button.isEnabled()
    dialog.reject()
    assert kit.panel.settings_dialog is None


def test_config_dialog_medidores_y_cierre(kit: Kit, qtbot: QtBot) -> None:
    from tests.synth import tone  # noqa: PLC0415

    from meeting_copilot.adapters.audio.fake import FakeAudioDevices  # noqa: PLC0415
    from meeting_copilot.app.session_setup import SessionSetup  # noqa: PLC0415
    from meeting_copilot.bootstrap import RegistryCatalog  # noqa: PLC0415
    from meeting_copilot.ui.config_dialog import ConfigDialog  # noqa: PLC0415

    other = AudioDevice("Micrófono USB", DeviceKind.MICROFONO)
    devices = FakeAudioDevices({MIC: [], other: [tone(0.1)], SPEAKERS: [tone(0.1)]})
    setup = SessionSetup(devices, RegistryCatalog(), kit.folder)
    dialog = ConfigDialog(setup, setup.defaults(), kit.panel.look())
    assert dialog.meters.open_sources == 2
    assert dialog.me_meter.value == 0
    assert dialog.others_meter.value > 0
    dialog.microphone.setCurrentIndex(dialog.microphone.findData(other.name))
    assert dialog.me_meter.value > 0  # mide el micrófono nuevo
    assert dialog.meters.open_sources == 2
    dialog.refresh.click()
    assert dialog.microphone.currentData() == other.name
    assert dialog.meters.open_sources == 2
    dialog.reject()
    assert dialog.meters.open_sources == 0


def test_config_dialog_guardar_aplica_idioma_y_tema(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.start()
    wait_phrases(qtbot, kit)
    kit.answers.queue = [Answer.DISCARD]
    kit.panel.stop()
    kit.panel.open_settings()
    dialog = kit.panel.settings_dialog
    assert dialog is not None
    dialog.language.setCurrentIndex(dialog.language.findData("es"))
    dialog.theme.setCurrentIndex(dialog.theme.findData("dark"))
    dialog.folder.setText("C:/Otra carpeta")
    dialog.save_button.click()
    assert kit.store.settings is not None
    assert kit.store.settings.language == "es"
    assert kit.store.settings.folder == Path("C:/Otra carpeta")
    assert kit.panel.window.start_button.text() == "Empezar"
    assert kit.panel.tray.quit_action.text() == "Salir"
    assert kit.panel.theme.palette is NIGHT
    assert kit.panel.window.model.phrases == 2
    kit.panel.apply_settings(replace(kit.store.settings, theme=ThemeChoice.SYSTEM))


def test_config_dialog_cambio_de_idioma_con_reunion_en_marcha(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.start()
    wait_phrases(qtbot, kit)
    kit.panel.apply_settings(replace(kit.panel.settings, language="es"))
    assert kit.panel.window.start_button.text() == "Parar"
    assert kit.panel.window.status.text() == "Escuchando"
    assert kit.panel.tray.start_stop_action.text() == "Parar"
    assert kit.panel.listening
    assert kit.panel.window.model.phrases == 2


def test_config_dialog_motor_no_disponible_no_deja_guardar(
    kit: Kit, monkeypatch: pytest.MonkeyPatch
) -> None:
    from meeting_copilot.bootstrap import RegistryCatalog  # noqa: PLC0415

    missing = Notice(NoticeCode.MODEL_MISSING, {"name": "fake", "command": "just modelos"})
    monkeypatch.setattr(RegistryCatalog, "_option", _unavailable(missing))
    kit.panel.open_settings()
    dialog = kit.panel.settings_dialog
    assert dialog is not None
    assert dialog.recognizer_state.text() == "missing"
    assert "just modelos" in dialog.reason.text()
    assert not dialog.save_button.isEnabled()
    dialog.reject()


def _unavailable(reason: Notice):
    from meeting_copilot.core.model import EngineOption  # noqa: PLC0415

    def option(self: object, name: str) -> EngineOption:
        return EngineOption(name, name, available=False, reason=reason)

    return option


def test_config_dialog_dispositivo_guardado_que_ya_no_esta(
    qapp: QApplication, tmp_path: Path
) -> None:
    from meeting_copilot.core.model import Settings  # noqa: PLC0415

    settings = Settings("Micrófono de ayer", SPEAKERS.name, "fake", "fake", tmp_path)
    kit = make_panel(qapp, tmp_path, settings=settings)
    try:
        kit.panel.open_settings()
        dialog = kit.panel.settings_dialog
        assert dialog is not None
        assert dialog.microphone.currentText() == "Micrófono de ayer (not found)"
        assert dialog.meters.open_sources == 1
        dialog.reject()
    finally:
        cleanup(kit)


def test_config_dialog_bloqueada_mientras_escucha(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.start()
    assert not kit.panel.window.settings_button.isEnabled()
    kit.panel.open_settings()
    assert kit.panel.settings_dialog is None
    assert kit.panel.window.notices.texts == ["Stop the meeting to change the settings."]


def test_config_dialog_sin_dispositivos(qapp: QApplication, tmp_path: Path) -> None:
    from meeting_copilot.adapters.audio.fake import FakeAudioDevices  # noqa: PLC0415
    from meeting_copilot.app.session_setup import SessionSetup  # noqa: PLC0415
    from meeting_copilot.bootstrap import RegistryCatalog  # noqa: PLC0415
    from meeting_copilot.ui.config_dialog import ConfigDialog  # noqa: PLC0415

    kit = make_panel(qapp, tmp_path)
    try:
        setup = SessionSetup(FakeAudioDevices({}), RegistryCatalog(), tmp_path)
        dialog = ConfigDialog(setup, setup.defaults(), kit.panel.look())
        assert dialog.microphone.currentText() == "(none)"
        assert dialog.meters.open_sources == 0
        dialog.reject()
    finally:
        cleanup(kit)


# --- reuniones -------------------------------------------------------------------------------


def test_reuniones_lista_lectura_y_borrar(kit: Kit) -> None:
    archive = MarkdownArchive()
    old = archive.save(meeting("Vieja", START - timedelta(days=1)), kit.folder)
    new = archive.save(meeting("Nueva"), kit.folder)
    (kit.folder / "notas.md").write_text("# notas\n", encoding="utf-8")
    kit.panel.confirm_delete = lambda: True
    kit.panel.open_meetings()
    dialog = kit.panel.meetings_dialog
    assert isinstance(dialog, MeetingsDialog)
    rows = [
        [dialog.list.topLevelItem(i).text(c) for c in range(4)]  # type: ignore[union-attr]
        for i in range(dialog.list.topLevelItemCount())
    ]
    assert rows[0] == ["Dec 6, 2026 10:30", "Nueva", "00:01:00", "2"]
    assert rows[1][1] == "Vieja"
    assert rows[2][1] == "notas.md (cannot be read)"
    assert dialog.text.toPlainText().splitlines() == [
        "10:30:12  Otros  Buenos días.",
        "10:30:18  Yo  Empezamos.",
    ]
    dialog.select(2)
    assert dialog.text.toPlainText() == "That meeting could not be read."
    dialog.select(1)
    dialog.delete_selected()
    assert not old.exists()
    assert [s.path for s in dialog.summaries][:1] == [new]
    assert dialog.list.topLevelItemCount() == 2
    dialog.accept()
    assert kit.panel.meetings_dialog is None


def test_reuniones_borrar_cancelado_y_fallido(kit: Kit) -> None:
    path = MarkdownArchive().save(meeting(), kit.folder)
    answers = [False, True]
    kit.panel.confirm_delete = lambda: answers.pop(0)
    kit.panel.open_meetings()
    dialog = kit.panel.meetings_dialog
    assert dialog is not None
    dialog.delete_selected()
    assert path.exists()
    path.unlink()  # alguien lo borró fuera del programa
    dialog.delete_selected()
    assert "could not be deleted" in dialog.text.toPlainText()
    dialog.accept()


def test_reuniones_vacia_y_fichero_que_cambia(kit: Kit) -> None:
    kit.panel.open_meetings()
    dialog = kit.panel.meetings_dialog
    assert dialog is not None
    assert dialog.list.topLevelItemCount() == 0
    assert dialog.text.placeholderText() == "No saved meetings yet."
    assert not dialog.delete_button.isEnabled()
    dialog.delete_selected()  # sin selección: nada
    dialog.accept()
    path = MarkdownArchive().save(meeting(), kit.folder)
    kit.panel.open_meetings()
    dialog = kit.panel.meetings_dialog
    assert dialog is not None
    path.write_text("---\nroto\n", encoding="utf-8")
    dialog.select(0)
    dialog.list.clearSelection()
    dialog.select(0)
    assert dialog.text.toPlainText() == "That meeting could not be read."
    dialog.list.setCurrentItem(None)  # type: ignore[arg-type]
    assert dialog.text.toPlainText() == ""
    dialog.accept()


def test_reuniones_fechas_en_espanol(qapp: QApplication, tmp_path: Path) -> None:
    kit = make_panel(qapp, tmp_path, languages=("es-ES",))
    try:
        MarkdownArchive().save(meeting(), kit.folder)
        kit.panel.open_meetings()
        dialog = kit.panel.meetings_dialog
        assert dialog is not None
        assert dialog.list.topLevelItem(0).text(0) == "6 dic 2026 10:30"  # type: ignore[union-attr]
        dialog.accept()
    finally:
        cleanup(kit)


def test_reuniones_abiertas_siguen_al_idioma_y_la_carpeta(kit: Kit, tmp_path: Path) -> None:
    other = tmp_path / "otra"
    archive = MarkdownArchive()
    archive.save(meeting("Aquí"), kit.folder)
    archive.save(meeting("Allí"), other)
    kit.panel.open_meetings()
    dialog = kit.panel.meetings_dialog
    assert dialog is not None
    assert dialog.windowTitle() == "Meetings"
    kit.panel.apply_settings(replace(kit.panel.settings, language="es", folder=other))
    assert dialog.folder == other
    assert dialog.windowTitle() == "Reuniones"
    assert dialog.list.headerItem().text(0) == "Fecha"
    assert dialog.open_folder.text() == "Abrir carpeta"
    item = dialog.list.topLevelItem(0)
    assert item is not None
    assert item.text(1) == "Allí"
    assert item.text(0) == "6 dic 2026 10:30"
    dialog.accept()


def test_reuniones_abiertas_conservan_la_elegida(kit: Kit) -> None:
    archive = MarkdownArchive()
    archive.save(meeting("Vieja", START - timedelta(days=1)), kit.folder)
    archive.save(meeting("Nueva"), kit.folder)
    kit.panel.open_meetings()
    dialog = kit.panel.meetings_dialog
    assert dialog is not None
    dialog.select(1)
    kit.panel.theme.set_choice(ThemeChoice.DARK)
    item = dialog.list.currentItem()
    assert item is not None
    assert item.text(1) == "Vieja"
    kit.panel.theme.set_choice(ThemeChoice.SYSTEM)
    dialog.accept()


def test_dialogos_abiertos_repintan_los_iconos_con_el_tema(kit: Kit) -> None:
    kit.panel.open_meetings()
    meetings = kit.panel.meetings_dialog
    kit.panel.open_settings()
    settings = kit.panel.settings_dialog
    assert meetings is not None
    assert settings is not None
    for choice in (ThemeChoice.DARK, ThemeChoice.LIGHT):
        kit.panel.theme.set_choice(choice)
        for button, which in (
            (settings.refresh, Icon.REFRESH),
            (settings.choose, Icon.FOLDER),
            (meetings.open_folder, Icon.FOLDER),
            (meetings.delete_button, Icon.DELETE),
        ):
            assert button.icon().cacheKey() == kit.panel.icon(which).cacheKey(), (choice, which)
    kit.panel.theme.set_choice(ThemeChoice.SYSTEM)
    settings.reject()
    meetings.accept()


# --- tema e iconos ---------------------------------------------------------------------------


@pytest.mark.parametrize("palette", [NIGHT, DAY], ids=["noche", "dia"])
def test_tema_contrastes(palette: Palette) -> None:
    low = [
        (name, back, round(contrast(color, getattr(palette, back)), 2))
        for name, back, color in text_pairs(palette)
        if contrast(color, getattr(palette, back)) < 4.5
    ]
    assert not low, low
    assert contrast(palette.background, palette.danger) >= 4.5


def test_tema_sigue_a_windows_y_se_fuerza(qapp: QApplication, qtbot: QtBot) -> None:
    theme = ThemeController(qapp)
    try:
        hints = QGuiApplication.styleHints()
        with qtbot.waitSignal(theme.changed):
            hints.colorSchemeChanged.emit(Qt.ColorScheme.Dark)
        assert theme.palette is NIGHT
        assert qapp.palette().window().color().name() == NIGHT.background
        hints.colorSchemeChanged.emit(Qt.ColorScheme.Light)
        assert theme.palette is DAY
        theme.set_choice(ThemeChoice.DARK)
        hints.colorSchemeChanged.emit(Qt.ColorScheme.Light)  # forzado: no cambia
        assert theme.palette is NIGHT
        theme.set_choice(ThemeChoice.LIGHT)
        assert theme.palette is DAY
        assert NIGHT.background in theme.palette.background or theme.palette is DAY
    finally:
        theme.set_choice(ThemeChoice.SYSTEM)
        theme.deleteLater()


def test_tema_repinta_los_iconos(kit: Kit) -> None:
    light = kit.panel.icon(Icon.START).cacheKey()
    kit.panel.apply_settings(replace(kit.panel.settings, theme=ThemeChoice.DARK))
    assert kit.panel.icon(Icon.START).cacheKey() != light
    assert kit.panel.window.start_button.icon().cacheKey() == kit.panel.icon(Icon.START).cacheKey()
    kit.panel.apply_settings(replace(kit.panel.settings, theme=ThemeChoice.SYSTEM))


@pytest.mark.parametrize("icon", list(Icon))
def test_iconos_existen_y_cargan(qapp: QApplication, icon: Icon) -> None:
    source = svg(icon)
    assert source.startswith("<svg")
    assert "currentColor" in source
    made = make_icon(icon, "#123456")
    assert not made.isNull()
    assert made.availableSizes()


def test_iconos_en_ventana_y_botones(kit: Kit) -> None:
    window = kit.panel.window
    assert not window.windowIcon().isNull()
    for button in (
        window.start_button,
        window.save_button,
        window.settings_button,
        window.meetings_button,
    ):
        assert not button.icon().isNull()
    assert all(not a.icon().isNull() for a in kit.panel.tray.menu.actions() if not a.isSeparator())


def test_medidor_en_decibelios() -> None:
    assert level_fraction(0.0) == 0.0
    assert level_fraction(1.0) == 1.0
    assert level_fraction(0.001) == pytest.approx(0.0)
    assert level_fraction(0.0316) == pytest.approx(0.5, abs=0.01)


# --- rendimiento -----------------------------------------------------------------------------


def test_rendimiento_frase_con_5000_en_la_lista(qapp: QApplication, qtbot: QtBot) -> None:
    from meeting_copilot.ui.i18n.en import TEXTS  # noqa: PLC0415

    model = TranscriptModel()
    view = make_view(model, lambda: TEXTS, lambda: DAY)
    qtbot.addWidget(view)
    view.resize(600, 400)
    view.show()
    for i in range(5000):
        model.add_utterance(Utterance(Speaker.OTROS, f"frase número {i} de la reunión", i, i))
    qtbot.wait(50)
    durations: list[float] = []
    for i in range(30):
        begin = time.perf_counter()
        model.add_utterance(Utterance(Speaker.YO, "una más", 6000.0 + i, 6001.0 + i))
        view.scrollToBottom()
        durations.append(time.perf_counter() - begin)
    assert statistics.median(durations) < 0.005, durations


def test_tema_fechas_con_qlocale() -> None:
    from PySide6.QtCore import QDate  # noqa: PLC0415

    assert QLocale("es").toString(QDate(2026, 12, 6), "d MMM yyyy") == "6 dic 2026"


_ = (AudioDevice, DeviceKind, QDialog)


def test_reuniones_borrar_la_reunion_abierta_la_deja_sin_guardar(kit: Kit, qtbot: QtBot) -> None:
    kit.panel.start()
    wait_phrases(qtbot, kit)
    kit.panel.save()
    assert not kit.panel.unsaved
    kit.panel.confirm_delete = lambda: True
    kit.panel.open_meetings()
    dialog = kit.panel.meetings_dialog
    assert isinstance(dialog, MeetingsDialog)
    dialog.select(0)
    dialog.delete_selected()
    assert kit.files() == []
    assert kit.panel.unsaved
    dialog.accept()
    kit.panel.quit()
    assert kit.answers.asked == 1
