"""Fuente de audio desde un WAV de 16 kHz mono: para el banco de audio y para probar sin micrófono.

Solo lee. La aplicación nunca escribe audio en disco.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from meeting_copilot.core.model import SAMPLE_RATE, AudioFrame, Samples, Speaker
from meeting_copilot.core.ports import Clock, FrameCallback

CHUNK_SECONDS = 0.1
_SAMPLE_WIDTH = 2  # 16 bits
_INT16_SCALE = 32768.0


def read_wav(path: Path) -> Samples:
    """Muestras float32 entre -1 y 1 de un WAV de 16 kHz mono en 16 bits, o error con su formato."""
    with wave.open(str(path), "rb") as wav:
        rate, channels, width = wav.getframerate(), wav.getnchannels(), wav.getsampwidth()
        if (rate, channels, width) != (SAMPLE_RATE, 1, _SAMPLE_WIDTH):
            msg = (
                f"{path.name}: {rate} Hz, {channels} canales y {width * 8} bits; "
                f"se espera {SAMPLE_RATE} Hz, mono y 16 bits."
            )
            raise ValueError(msg)
        raw = wav.readframes(wav.getnframes())
    return (np.frombuffer(raw, dtype="<i2").astype(np.float32) / _INT16_SCALE).astype(np.float32)


class WavFileSource:
    """Entrega el WAV en trozos de 100 ms, en el mismo hilo, al llamar a `start`."""

    def __init__(self, speaker: Speaker, path: Path) -> None:
        self._speaker = speaker
        self._samples = read_wav(path)
        self.running = False

    @property
    def speaker(self) -> Speaker:
        return self._speaker

    @property
    def duration(self) -> float:
        return len(self._samples) / SAMPLE_RATE

    def start(self, on_frame: FrameCallback, clock: Clock) -> None:
        self.running = True
        origin = clock()
        step = round(CHUNK_SECONDS * SAMPLE_RATE)
        for offset in range(0, len(self._samples), step):
            if not self.running:
                return
            chunk = self._samples[offset : offset + step]
            on_frame(AudioFrame(self._speaker, chunk, origin + offset / SAMPLE_RATE))

    def stop(self) -> None:
        self.running = False
