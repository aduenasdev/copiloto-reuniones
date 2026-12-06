"""Contrato de las fuentes de audio, de los dispositivos, de la configuración y del archivo.

Cada adaptador nuevo se añade a su lista.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
from tests.synth import silence, tone
from tests.test_wasapi import World

from meeting_copilot.adapters.audio.fake import FakeAudioDevices, FakeAudioSource
from meeting_copilot.adapters.audio.wasapi import WasapiDevices
from meeting_copilot.adapters.audio.wav_file import WavFileSource
from meeting_copilot.adapters.settings.fake import InMemorySettings
from meeting_copilot.adapters.settings.toml_file import TomlSettings
from meeting_copilot.adapters.storage.fake import InMemoryArchive
from meeting_copilot.adapters.storage.markdown_archive import MarkdownArchive
from meeting_copilot.core.errors import AudioDeviceError, MeetingFormatError
from meeting_copilot.core.model import (
    AudioDevice,
    AudioFrame,
    DeviceKind,
    Meeting,
    Settings,
    Speaker,
    ThemeChoice,
    Utterance,
    speaker_for,
)
from meeting_copilot.core.ports import (
    AudioDevices,
    AudioSource,
    Clock,
    FrameCallback,
    MeetingArchive,
    SettingsStore,
)

AUDIO = Path(__file__).parents[1] / "audio"
SOURCES: dict[str, Callable[[], AudioSource]] = {
    "fake": lambda: FakeAudioSource(Speaker.OTROS, [tone(0.2), silence(0.2)]),
    "wav": lambda: WavFileSource(Speaker.YO, AUDIO / "limpio-raul.wav"),
}


class _Delivering:
    """Fuente WASAPI con la librería falsa de `tests/test_wasapi.py`: entrega 300 ms al arrancar."""

    def __init__(self) -> None:
        self._world = World()
        devices = WasapiDevices(self._world.backend())
        mic = next(d for d in devices.devices() if d.kind is DeviceKind.MICROFONO)
        self._source = devices.open(mic)
        self.speaker = self._source.speaker

    def start(self, on_frame: FrameCallback, clock: Clock) -> None:
        self._source.start(on_frame, clock)
        for _ in range(3):
            self._world.streams[-1].feed(np.full(9600, 0.1, dtype=np.float32))

    def stop(self) -> None:
        self._source.stop()


SOURCES["wasapi-falso"] = _Delivering
DEVICES: dict[str, Callable[[], AudioDevices]] = {
    "fake": FakeAudioDevices,
    "wasapi-falso": lambda: WasapiDevices(World().backend()),
}
STORES: dict[str, Callable[[Path], SettingsStore]] = {
    "toml": lambda folder: TomlSettings(folder / "config.toml"),
    "memoria": lambda _: InMemorySettings(),
}
ARCHIVES: dict[str, Callable[[], MeetingArchive]] = {
    "markdown": MarkdownArchive,
    "memoria": InMemoryArchive,
}
START = datetime(2026, 12, 6, 10, 30, tzinfo=timezone(timedelta(hours=1)))


def meeting(title: str = "Revisión", start: datetime = START) -> Meeting:
    return Meeting(
        title=title,
        started_at=start,
        duration_s=60,
        microphone="Micrófono",
        output="Altavoces",
        detector="fake",
        recognizer="fake",
        utterances=(
            Utterance(Speaker.OTROS, "Buenos días.", 12.0, 13.5),
            Utterance(Speaker.YO, "Empezamos.", 18.0, 19.0),
        ),
        language="es",
        label_me="Yo",
        label_others="Otros",
    )


@pytest.mark.parametrize("factory", SOURCES.values(), ids=SOURCES.keys())
def test_contracts_fuente_entrega_trozos_validos(factory: Callable[[], AudioSource]) -> None:
    source = factory()
    received: list[AudioFrame] = []
    source.start(received.append, lambda: 0.0)
    source.stop()
    after_stop = len(received)
    for frame in received:
        assert frame.speaker is source.speaker
        assert frame.samples.dtype == np.float32
        assert frame.samples.ndim == 1
    starts = [frame.start for frame in received]
    assert starts == sorted(starts)
    assert len(received) == after_stop


@pytest.mark.parametrize("factory", STORES.values(), ids=STORES.keys())
def test_contracts_configuracion_ida_y_vuelta(
    factory: Callable[[Path], SettingsStore], tmp_path: Path
) -> None:
    store = factory(tmp_path)
    assert store.load() is None
    settings = Settings("Mic «1»", "Altavoces", "fake", "fake", tmp_path, ThemeChoice.DARK, "es")
    store.save(settings)
    assert store.load() == settings


@pytest.mark.parametrize("factory", ARCHIVES.values(), ids=ARCHIVES.keys())
def test_contracts_archivo(factory: Callable[[], MeetingArchive], tmp_path: Path) -> None:
    archive = factory()
    old = archive.save(meeting("Antigua", START - timedelta(days=1)), tmp_path)
    path = archive.save(meeting(), tmp_path)
    loaded = archive.load(path)
    assert loaded.path == path
    assert [(u.speaker, u.text, u.start) for u in loaded.utterances] == [
        (Speaker.OTROS, "Buenos días.", 12.0),
        (Speaker.YO, "Empezamos.", 18.0),
    ]
    assert archive.save(loaded, tmp_path) == path  # sobrescribe
    summaries = archive.summaries(tmp_path)
    assert [s.path for s in summaries] == [path, old]
    assert summaries[0].title == "Revisión"
    assert summaries[0].phrases == 2
    archive.delete(old)
    assert [s.path for s in archive.summaries(tmp_path)] == [path]
    with pytest.raises((FileNotFoundError, MeetingFormatError)):
        archive.load(old)


@pytest.mark.parametrize("factory", DEVICES.values(), ids=DEVICES.keys())
def test_contracts_dispositivos(factory: Callable[[], AudioDevices]) -> None:
    catalog = factory()
    devices = catalog.devices()
    assert devices
    for kind in DeviceKind:
        assert sum(d.is_default for d in devices if d.kind is kind) <= 1
    for device in devices:
        assert catalog.open(device).speaker is speaker_for(device.kind)
    with pytest.raises(AudioDeviceError, match="«No existe»"):
        catalog.open(AudioDevice("No existe", DeviceKind.MICROFONO))
