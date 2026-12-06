"""Detector de voz falso: un trozo con nivel bajo es una pausa. Para pruebas, sin modelo."""

from __future__ import annotations

import numpy as np

from meeting_copilot.core.model import AudioFrame, AudioLevel, Samples, Speaker, SpeechSegment


class FakeVoiceActivityDetector:
    """Junta los trozos con voz hasta el primero en silencio (nivel por debajo de `threshold`)."""

    def __init__(self, threshold: float = 0.01) -> None:
        self._threshold = threshold
        self._pending: list[Samples] = []
        self._speaker: Speaker | None = None
        self._start = 0.0

    def feed(self, frame: AudioFrame) -> list[SpeechSegment]:
        if AudioLevel.of(frame).rms >= self._threshold:
            if not self._pending:
                self._speaker = frame.speaker
                self._start = frame.start
            self._pending.append(frame.samples)
            return []
        return self.flush()

    def flush(self) -> list[SpeechSegment]:
        if not self._pending or self._speaker is None:
            return []
        segment = SpeechSegment(self._speaker, np.concatenate(self._pending), self._start)
        self._pending = []
        return [segment]
