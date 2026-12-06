"""Contrato de las fuentes de audio y del guardado. Cada adaptador nuevo se añade a su lista."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from tests.synth import silence, tone
from tests.test_wasapi import World

from meeting_copilot.adapters.audio.fake import FakeAudioDevices, FakeAudioSource
from meeting_copilot.adapters.audio.wasapi import WasapiDevices
from meeting_copilot.adapters.audio.wav_file import WavFileSource
from meeting_copilot.adapters.storage.fake import InMemoryTranscriptSink
from meeting_copilot.core.errors import AudioDeviceError
from meeting_copilot.core.model import (
    AudioDevice,
    AudioFrame,
    DeviceKind,
    Speaker,
    Transcript,
    Utterance,
    speaker_for,
)
from meeting_copilot.core.ports import (
    AudioDevices,
    AudioSource,
    Clock,
    FrameCallback,
    TranscriptSink,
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
SINKS: dict[str, Callable[[], TranscriptSink]] = {
    "memoria": InMemoryTranscriptSink,
}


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


@pytest.mark.parametrize("factory", SINKS.values(), ids=SINKS.keys())
def test_contracts_guardar_no_cambia_la_transcripcion(
    factory: Callable[[], TranscriptSink], tmp_path: Path
) -> None:
    transcript = Transcript()
    transcript.add(Utterance(Speaker.YO, "hola", 0.0, 1.0))
    before = transcript.utterances
    factory().save(transcript, tmp_path / "reunion.md")
    assert transcript.utterances == before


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
