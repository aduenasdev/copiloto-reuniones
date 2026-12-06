"""Dominio: validación del audio, orden de la transcripción y nivel."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.synth import silence, tone

from meeting_copilot.core.model import (
    SAMPLE_RATE,
    AudioDevice,
    AudioFrame,
    AudioLevel,
    DeviceKind,
    Speaker,
    SpeechSegment,
    Transcript,
    Utterance,
    speaker_for,
)


def test_model_audio_frame_duracion_y_fin() -> None:
    frame = AudioFrame(Speaker.YO, silence(0.5), start=2.0)
    assert frame.duration == pytest.approx(0.5)
    assert frame.end == pytest.approx(2.5)


@pytest.mark.parametrize(
    "samples",
    [
        np.zeros(10, dtype=np.float64),
        np.zeros((10, 2), dtype=np.float32),
    ],
    ids=["float64", "estereo"],
)
def test_model_audio_rechaza_formato_incorrecto(samples: np.ndarray[tuple[int, ...]]) -> None:
    with pytest.raises(ValueError, match="float32 en una dimensión"):
        AudioFrame(Speaker.OTROS, samples, 0.0)  # pyright: ignore[reportArgumentType]
    with pytest.raises(ValueError, match="float32 en una dimensión"):
        SpeechSegment(Speaker.OTROS, samples, 0.0)  # pyright: ignore[reportArgumentType]


def test_model_segmento_fin() -> None:
    segment = SpeechSegment(Speaker.YO, silence(1.0), start=3.0)
    assert segment.end == pytest.approx(4.0)
    assert len(segment.samples) == SAMPLE_RATE


@given(st.lists(st.floats(min_value=0, max_value=3600, allow_nan=False), max_size=30))
def test_model_transcripcion_ordenada_por_inicio(starts: list[float]) -> None:
    transcript = Transcript()
    for index, start in enumerate(starts):
        transcript.add(Utterance(Speaker.YO, str(index), start, start + 1))
    got = [u.start for u in transcript.utterances]
    assert got == sorted(starts)
    assert len(transcript) == len(starts)
    # Con el mismo inicio, se respeta el orden de llegada.
    for a, b in zip(transcript.utterances, transcript.utterances[1:], strict=False):
        if a.start == b.start:
            assert int(a.text) < int(b.text)


def test_model_nivel() -> None:
    assert AudioLevel.of(AudioFrame(Speaker.YO, silence(0.1), 0.0)).rms == 0.0
    assert AudioLevel.of(AudioFrame(Speaker.YO, silence(0), 0.0)).rms == 0.0
    level = AudioLevel.of(AudioFrame(Speaker.OTROS, tone(1.0, amplitude=0.3), 0.0))
    assert level.speaker is Speaker.OTROS
    assert level.rms == pytest.approx(0.3 / np.sqrt(2), rel=1e-3)
    loud = np.full(100, 2.0, dtype=np.float32)
    assert AudioLevel.of(AudioFrame(Speaker.YO, loud, 0.0)).rms == 1.0


def test_model_tipo_de_dispositivo_y_hablante() -> None:
    assert speaker_for(DeviceKind.MICROFONO) is Speaker.YO
    assert speaker_for(DeviceKind.SALIDA) is Speaker.OTROS
    assert DeviceKind.SALIDA.with_article == "la salida"
    assert DeviceKind.MICROFONO.with_article == "el micrófono"
    assert DeviceKind.SALIDA.default_label == "predeterminada"
    assert AudioDevice("Altavoces", DeviceKind.SALIDA) == AudioDevice(
        "Altavoces", DeviceKind.SALIDA
    )
