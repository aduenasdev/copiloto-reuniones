"""Adaptador de WAV (spec `banco-de-audio`, «Fuente de audio desde un WAV»)."""

from __future__ import annotations

import itertools
import wave
from pathlib import Path

import numpy as np
import pytest

from meeting_copilot.adapters.audio.wav_file import WavFileSource, read_wav
from meeting_copilot.core.model import SAMPLE_RATE, AudioFrame, Speaker

AUDIO = Path(__file__).parent / "audio"


def test_wav_trozos_de_100_ms_con_el_reloj() -> None:
    path = AUDIO / "limpio-sabina.wav"
    source = WavFileSource(Speaker.YO, path)
    frames: list[AudioFrame] = []
    source.start(frames.append, lambda: 5.0)
    source.stop()
    step = SAMPLE_RATE // 10
    assert all(len(f.samples) == step for f in frames[:-1])
    assert 0 < len(frames[-1].samples) <= step
    assert sum(len(f.samples) for f in frames) == len(read_wav(path))
    assert frames[0].start == pytest.approx(5.0)
    for previous, current in itertools.pairwise(frames):
        assert current.start == pytest.approx(previous.end)
    assert all(f.samples.dtype == np.float32 and f.samples.ndim == 1 for f in frames)
    assert all(f.speaker is Speaker.YO for f in frames)
    assert source.duration == pytest.approx(len(read_wav(path)) / SAMPLE_RATE)


def test_wav_parar_desde_el_callback_corta_la_entrega() -> None:
    source = WavFileSource(Speaker.OTROS, AUDIO / "silencio.wav")
    frames: list[AudioFrame] = []

    def on_frame(frame: AudioFrame) -> None:
        frames.append(frame)
        if len(frames) == 3:
            source.stop()

    source.start(on_frame, lambda: 0.0)
    assert len(frames) == 3


def test_wav_formato_equivocado(tmp_path: Path) -> None:
    path = tmp_path / "estereo.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(48_000)
        wav.writeframes(b"\x00\x00" * 2 * 480)
    with pytest.raises(ValueError, match="48000 Hz, 2 canales") as error:
        WavFileSource(Speaker.YO, path)
    assert "16000 Hz, mono" in str(error.value)
