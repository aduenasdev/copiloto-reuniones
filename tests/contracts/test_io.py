"""Contrato de las fuentes de audio y del guardado. Cada adaptador nuevo se añade a su lista."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from tests.synth import silence, tone

from meeting_copilot.adapters.audio.fake import FakeAudioSource
from meeting_copilot.adapters.audio.wav_file import WavFileSource
from meeting_copilot.adapters.storage.fake import InMemoryTranscriptSink
from meeting_copilot.core.model import AudioFrame, Speaker, Transcript, Utterance
from meeting_copilot.core.ports import AudioSource, TranscriptSink

AUDIO = Path(__file__).parents[1] / "audio"
SOURCES: dict[str, Callable[[], AudioSource]] = {
    "fake": lambda: FakeAudioSource(Speaker.OTROS, [tone(0.2), silence(0.2)]),
    "wav": lambda: WavFileSource(Speaker.YO, AUDIO / "limpio-raul.wav"),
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
