"""Fuente de audio falsa: entrega unos trozos fijos al arrancar. Para pruebas, sin micrófono."""

from __future__ import annotations

from collections.abc import Sequence

from meeting_copilot.core.model import SAMPLE_RATE, AudioFrame, Samples, Speaker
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
