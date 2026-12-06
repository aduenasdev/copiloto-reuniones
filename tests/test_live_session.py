"""Sesión en vivo (spec `sesion-en-vivo`), con adaptadores falsos y audio sintético."""

from __future__ import annotations

import logging

import pytest
from tests.synth import silence, tone

from meeting_copilot.adapters.asr.fake import FakeSpeechRecognizer
from meeting_copilot.adapters.audio.fake import FakeAudioSource
from meeting_copilot.adapters.vad.fake import FakeVoiceActivityDetector
from meeting_copilot.app.live_session import LiveSession
from meeting_copilot.core.model import (
    AudioFrame,
    AudioLevel,
    EngineInfo,
    Speaker,
    SpeechSegment,
    Utterance,
)
from meeting_copilot.core.ports import AudioSource, FrameCallback, SpeechRecognizer

MEETING_TEXT = "texto privado de la reunión"


class Recorder:
    def __init__(self) -> None:
        self.utterances: list[Utterance] = []
        self.levels: list[AudioLevel] = []
        self.errors: list[str] = []

    def on_utterance(self, utterance: Utterance) -> None:
        self.utterances.append(utterance)

    def on_level(self, level: AudioLevel) -> None:
        self.levels.append(level)

    def on_error(self, message: str) -> None:
        self.errors.append(message)


class FailingOnce:
    def __init__(self) -> None:
        self.calls = 0

    def info(self) -> EngineInfo:
        return EngineInfo("Falla", "MIT")

    def transcribe(self, segment: SpeechSegment) -> str:
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError(MEETING_TEXT)
        return "segunda frase"


class FailingVad:
    def feed(self, frame: AudioFrame) -> list[SpeechSegment]:
        raise ValueError(MEETING_TEXT)

    def flush(self) -> list[SpeechSegment]:
        return []


class BrokenSource:
    speaker = Speaker.OTROS

    def start(self, on_frame: FrameCallback) -> None:
        raise OSError("dispositivo no disponible")

    def stop(self) -> None:  # pragma: no cover - nunca llega a arrancar
        pass


def run(
    sources: list[AudioSource], recognizer: SpeechRecognizer | None = None
) -> tuple[LiveSession, Recorder]:
    recorder = Recorder()
    session = LiveSession(
        sources, FakeVoiceActivityDetector, recognizer or FakeSpeechRecognizer(), recorder
    )
    session.start()
    session.stop()
    return session, recorder


def test_live_session_yo_y_otros_ordenados_por_inicio() -> None:
    otros = FakeAudioSource(Speaker.OTROS, [silence(0.5), tone(0.5), silence(0.2)])
    yo = FakeAudioSource(Speaker.YO, [tone(0.5), silence(0.2)])
    session, recorder = run([otros, yo])
    utterances = session.transcript.utterances
    assert [u.speaker for u in utterances] == [Speaker.YO, Speaker.OTROS]
    assert [u.start for u in utterances] == pytest.approx([0.0, 0.5])
    assert utterances[1].end == pytest.approx(1.0)
    assert {u.text for u in utterances} == {"voz de 0.5 s"}
    assert sorted(recorder.utterances, key=lambda u: u.start) == list(utterances)


def test_live_session_frase_vacia_no_cuenta() -> None:
    source = FakeAudioSource(Speaker.YO, [tone(0.3), silence(0.1)])
    session, recorder = run([source], FakeSpeechRecognizer(["   "]))
    assert len(session.transcript) == 0
    assert recorder.utterances == []


def test_live_session_avisa_del_nivel_de_cada_trozo() -> None:
    source = FakeAudioSource(Speaker.OTROS, [tone(0.2), silence(0.2), tone(0.2)])
    _, recorder = run([source])
    assert len(recorder.levels) == 3
    assert all(0.0 <= level.rms <= 1.0 for level in recorder.levels)
    assert all(level.speaker is Speaker.OTROS for level in recorder.levels)
    assert recorder.levels[1].rms == 0.0


def test_live_session_fallo_del_motor_no_para_ni_filtra_texto(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    source = FakeAudioSource(Speaker.YO, [tone(0.3), silence(0.1), tone(0.3), silence(0.1)])
    session, recorder = run([source], FailingOnce())
    assert [u.text for u in session.transcript.utterances] == ["segunda frase"]
    assert len(recorder.errors) == 1
    assert "RuntimeError" in recorder.errors[0]
    assert MEETING_TEXT not in recorder.errors[0]
    assert MEETING_TEXT not in caplog.text
    assert "RuntimeError" in caplog.text


def test_live_session_fallo_del_detector_no_para() -> None:
    recorder = Recorder()
    source = FakeAudioSource(Speaker.YO, [tone(0.3)])
    session = LiveSession([source], FailingVad, FakeSpeechRecognizer(), recorder)
    session.start()
    session.stop()
    assert len(recorder.errors) == 1
    assert "detector de voz" in recorder.errors[0]
    assert MEETING_TEXT not in recorder.errors[0]


def test_live_session_voz_al_final_se_transcribe_al_parar() -> None:
    source = FakeAudioSource(Speaker.YO, [tone(0.4)])
    session, _ = run([source])
    assert [u.text for u in session.transcript.utterances] == ["voz de 0.4 s"]
    assert not session.running
    assert not source.running


def test_live_session_doble_arranque() -> None:
    source = FakeAudioSource(Speaker.YO, [])
    session = LiveSession([source], FakeVoiceActivityDetector, FakeSpeechRecognizer(), Recorder())
    session.start()
    with pytest.raises(RuntimeError, match="ya está en marcha"):
        session.start()
    assert session.running
    session.stop()
    assert not session.running
    session.stop()  # parar dos veces no hace nada


def test_live_session_fuente_que_no_arranca() -> None:
    good = FakeAudioSource(Speaker.YO, [tone(0.2)])
    session = LiveSession(
        [good, BrokenSource()], FakeVoiceActivityDetector, FakeSpeechRecognizer(), Recorder()
    )
    with pytest.raises(OSError, match="dispositivo"):
        session.start()
    assert not session.running
    assert not good.running
    assert len(session.transcript) == 1  # lo que ya había llegado no se pierde


def test_live_session_transcripcion_es_una_copia() -> None:
    session, _ = run([FakeAudioSource(Speaker.YO, [tone(0.2)])])
    copy = session.transcript
    copy.add(Utterance(Speaker.OTROS, "añadida fuera", 9.0, 10.0))
    assert len(session.transcript) == 1
