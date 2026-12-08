"""Panel de pruebas: adaptadores falsos, archivo en una carpeta temporal y bandeja simulada."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot
from tests.synth import silence, tone

from meeting_copilot.adapters.audio.fake import FakeAudioDevices
from meeting_copilot.adapters.settings.fake import InMemorySettings
from meeting_copilot.adapters.storage.markdown_archive import MarkdownArchive
from meeting_copilot.app.session_setup import SessionSetup
from meeting_copilot.bootstrap import RegistryCatalog
from meeting_copilot.core.model import AudioDevice, DeviceKind, Settings
from meeting_copilot.ui.panel import Answer, Panel, Services

MIC = AudioDevice("Micrófono Realtek", DeviceKind.MICROFONO, is_default=True)
SPEAKERS = AudioDevice("Altavoces Realtek", DeviceKind.SALIDA, is_default=True)


def fake_devices() -> FakeAudioDevices:
    return FakeAudioDevices(
        {MIC: [tone(0.3), silence(0.2)], SPEAKERS: [silence(0.5), tone(0.4), silence(0.2)]}
    )


class Answers:
    """Respuestas a la pregunta de guardar, en orden; apunta cuántas veces se preguntó."""

    def __init__(self) -> None:
        self.queue: list[Answer] = []
        self.asked = 0

    def __call__(self) -> Answer:
        self.asked += 1
        return self.queue.pop(0) if self.queue else Answer.CANCEL


class Kit:
    def __init__(self, panel: Panel, folder: Path, store: InMemorySettings) -> None:
        self.panel = panel
        self.folder = folder
        self.store = store
        self.answers = Answers()
        self.quits = 0
        panel.ask_save = self.answers
        panel.quit_app = self._quit

    def _quit(self) -> None:
        self.quits += 1

    def files(self) -> list[Path]:
        return sorted(self.folder.glob("*.md")) if self.folder.exists() else []


def make_panel(
    qapp: QApplication,
    folder: Path,
    *,
    settings: Settings | None = None,
    languages: tuple[str, ...] = ("en-US",),
    tray: bool = True,
    store: InMemorySettings | None = None,
    devices: FakeAudioDevices | None = None,
) -> Kit:
    setup = SessionSetup(devices or fake_devices(), RegistryCatalog(), folder)
    store = store or InMemorySettings(settings)
    services = Services(setup, store, MarkdownArchive())
    panel = Panel(qapp, services, system_languages=list(languages), tray_available=tray)
    return Kit(panel, folder, store)


def unfinished_voice() -> FakeAudioDevices:
    """Voz sin pausa final en las dos fuentes: sus frases solo salen al parar la sesión."""
    return FakeAudioDevices({MIC: [tone(0.3)], SPEAKERS: [silence(0.5), tone(0.4)]})


def cleanup(kit: Kit) -> None:
    panel = kit.panel
    if panel.meeting is not None and panel.meeting.session.running:
        panel.meeting.session.stop()
    panel.tray.icon.hide()
    panel.window.allow_close = True
    panel.window.close()
    panel.window.deleteLater()
    # El tema cuelga de la aplicación y escucha a Windows: si se queda vivo, cada cambio de tema
    # de una prueba posterior repinta otra vez todas las ventanas que hayan quedado.
    panel.theme.deleteLater()
    panel.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


@pytest.fixture
def kit(qapp: QApplication, qtbot: QtBot, tmp_path: Path) -> Iterator[Kit]:
    made = make_panel(qapp, tmp_path / "reuniones")
    qtbot.addWidget(made.panel.window)
    yield made
    cleanup(made)


def wait_phrases(qtbot: QtBot, kit: Kit, n: int = 2) -> None:
    qtbot.waitUntil(lambda: kit.panel.window.model.phrases >= n, timeout=5000)
