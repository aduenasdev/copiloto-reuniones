"""Fuente y dispositivos de audio falsos: trozos fijos al arrancar. Para pruebas, sin micrófono."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from meeting_copilot.core.errors import AudioDeviceError
from meeting_copilot.core.model import (
    SAMPLE_RATE,
    AudioDevice,
    AudioFrame,
    DeviceKind,
    Samples,
    Speaker,
    missing,
    speaker_for,
)
from meeting_copilot.core.ports import Clock, FrameCallback


class FakeAudioSource:
    """Entrega `chunks` seguidos, en el mismo hilo, al llamar a `start`, desde la hora del reloj."""

    def __init__(self, speaker: Speaker, chunks: Sequence[Samples]) -> None:
        self._speaker = speaker
        self._chunks = list(chunks)
        self.running = False

    @property
    def speaker(self) -> Speaker:
        return self._speaker

    def start(self, on_frame: FrameCallback, clock: Clock) -> None:
        self.running = True
        start = clock()
        for samples in self._chunks:
            on_frame(AudioFrame(self._speaker, samples, start))
            start += len(samples) / SAMPLE_RATE

    def stop(self) -> None:
        self.running = False


class FakeAudioDevices:
    """Dispositivos falsos con trozos fijos: para las pruebas y para el panel sin hardware."""

    def __init__(self, devices: Mapping[AudioDevice, Sequence[Samples]] | None = None) -> None:
        self._devices = dict(devices if devices is not None else _DEFAULT_DEVICES)

    def devices(self) -> list[AudioDevice]:
        return list(self._devices)

    def open(self, device: AudioDevice) -> FakeAudioSource:
        if device not in self._devices:
            msg = f"No encuentro {device.kind.with_article} «{device.name}»: ¿se ha desconectado?"
            raise AudioDeviceError(msg, missing(device))
        return FakeAudioSource(speaker_for(device.kind), self._devices[device])


_DEFAULT_DEVICES: dict[AudioDevice, Sequence[Samples]] = {
    AudioDevice("Micrófono falso", DeviceKind.MICROFONO, is_default=True): [],
    AudioDevice("Salida falsa", DeviceKind.SALIDA, is_default=True): [],
}
