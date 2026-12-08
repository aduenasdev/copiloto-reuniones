"""Contrato de los motores: todo adaptador registrado en `bootstrap` pasa la misma batería.

Un motor nuevo se registra en `bootstrap` y entra aquí sin tocar nada más. Las pruebas no exigen que
detecte o entienda el tono sintético (eso lo mide el banco de audio): exigen la forma del puerto.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from tests.synth import silence, tone

from meeting_copilot.bootstrap import DETECTORS, RECOGNIZERS
from meeting_copilot.core.errors import EngineUnavailableError
from meeting_copilot.core.model import AudioFrame, Speaker, SpeechSegment
from meeting_copilot.core.ports import SpeechRecognizer, VoiceActivityDetector


def frames(speaker: Speaker, *chunks: float) -> list[AudioFrame]:
    """Trozos alternos de tono y silencio de las duraciones dadas, seguidos en el tiempo."""
    out: list[AudioFrame] = []
    start = 0.0
    for index, seconds in enumerate(chunks):
        samples = tone(seconds) if index % 2 == 0 else silence(seconds)
        out.append(AudioFrame(speaker, samples, start))
        start += seconds
    return out


def build[T](factory: Callable[[], T]) -> T:
    """El motor, o la prueba saltada con el motivo si su modelo no está descargado."""
    try:
        return factory()
    except EngineUnavailableError as exc:
        pytest.skip(str(exc))


@pytest.mark.usefixtures("real_models")
@pytest.mark.parametrize("factory", DETECTORS.values(), ids=DETECTORS.keys())
def test_contracts_detector_silencio_sin_voz(
    factory: Callable[[], VoiceActivityDetector],
) -> None:
    vad = build(factory)
    assert vad.flush() == []
    for start in (0.0, 0.5, 1.0):
        assert vad.feed(AudioFrame(Speaker.OTROS, silence(0.5), start)) == []
    assert vad.flush() == []


@pytest.mark.usefixtures("real_models")
@pytest.mark.parametrize("factory", DETECTORS.values(), ids=DETECTORS.keys())
def test_contracts_detector_segmentos_dentro_de_lo_recibido(
    factory: Callable[[], VoiceActivityDetector],
) -> None:
    vad = build(factory)
    fed = frames(Speaker.YO, 0.5, 0.8, 0.5)
    segments = [s for frame in fed for s in vad.feed(frame)] + vad.flush()
    for segment in segments:
        assert segment.speaker is Speaker.YO
        assert segment.start >= 0.0
        assert segment.end <= fed[-1].end + 1e-6
    assert vad.flush() == []


@pytest.mark.usefixtures("real_models")
@pytest.mark.parametrize("factory", RECOGNIZERS.values(), ids=RECOGNIZERS.keys())
def test_contracts_motor_de_voz(factory: Callable[[], SpeechRecognizer]) -> None:
    recognizer = build(factory)
    text = recognizer.transcribe(SpeechSegment(Speaker.YO, tone(1.0), 0.0))
    assert isinstance(text, str)
    info = recognizer.info()
    assert info.name.strip()
    assert info.license.strip()
