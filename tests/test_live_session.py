"""Sesión en vivo (spec `sesion-en-vivo`), con adaptadores falsos y audio sintético."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from tests.listeners import Recorder
from tests.synth import silence, tone

from meeting_copilot.adapters.asr.fake import FakeSpeechRecognizer
from meeting_copilot.adapters.audio.fake import FakeAudioSource
from meeting_copilot.adapters.vad.fake import FakeVoiceActivityDetector
from meeting_copilot.app.live_session import LiveSession
from meeting_copilot.core.model import (
    AudioFrame,
    AudioLevel,
    EngineInfo,
    NoticeCode,
    Samples,
    Speaker,
    SpeechSegment,
    Transcript,
    Utterance,
)
from meeting_copilot.core.ports import AudioSource, Clock, FrameCallback, SpeechRecognizer

MEETING_TEXT = "texto privado de la reunión"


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
    """Falla al arrancar y, si se pide, también al parar."""

    speaker = Speaker.OTROS

    def __init__(self, *, fail_start: bool = True, fail_stop: bool = False) -> None:
        self.fail_start = fail_start
        self.fail_stop = fail_stop
        self.stopped = False

    def start(self, on_frame: FrameCallback, clock: Clock) -> None:
        if self.fail_start:
            raise OSError("dispositivo no disponible")

    def stop(self) -> None:
        self.stopped = True
        if self.fail_stop:
            raise OSError(MEETING_TEXT)


class ThreadedSource:
    """Entrega los trozos desde su propio hilo, como PyAudioWPatch."""

    def __init__(self, speaker: Speaker, inner: FakeAudioSource) -> None:
        self._inner = inner
        self.speaker = speaker
        self._thread: threading.Thread | None = None

    def start(self, on_frame: FrameCallback, clock: Clock) -> None:
        self._thread = threading.Thread(
            target=self._inner.start, args=(on_frame, clock), name="fuente"
        )
        self._thread.start()

    def stop(self) -> None:
        if self._thread is not None:
            self._thread.join()


class ThreadRecorder:
    def __init__(self) -> None:
        self.threads: set[str] = set()

    def info(self) -> EngineInfo:
        return EngineInfo("Hilos", "MIT")

    def transcribe(self, segment: SpeechSegment) -> str:
        self.threads.add(threading.current_thread().name)
        return "hola"


class FailingListener(Recorder):
    def on_utterance(self, utterance: Utterance) -> None:
        super().on_utterance(utterance)
        raise RuntimeError(MEETING_TEXT)

    def on_level(self, level: AudioLevel) -> None:
        raise RuntimeError(MEETING_TEXT)


def zero() -> float:
    return 0.0


def run(
    sources: list[AudioSource], recognizer: SpeechRecognizer | None = None
) -> tuple[LiveSession, Recorder]:
    recorder = Recorder()
    session = LiveSession(
        sources,
        FakeVoiceActivityDetector,
        recognizer or FakeSpeechRecognizer(),
        recorder,
        clock=zero,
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
    assert recorder.errors[0].code is NoticeCode.COMPONENT_FAILED
    assert recorder.errors[0].params == {"component": "recognizer", "error": "RuntimeError"}
    assert MEETING_TEXT not in caplog.text
    assert "RuntimeError" in caplog.text


def test_live_session_fallo_del_detector_no_para() -> None:
    recorder = Recorder()
    source = FakeAudioSource(Speaker.YO, [tone(0.3)])
    session = LiveSession([source], FailingVad, FakeSpeechRecognizer(), recorder, clock=zero)
    session.start()
    session.stop()
    assert len(recorder.errors) == 1
    assert recorder.errors[0].params == {"component": "detector", "error": "ValueError"}


def test_live_session_voz_al_final_se_transcribe_al_parar() -> None:
    source = FakeAudioSource(Speaker.YO, [tone(0.4)])
    session, _ = run([source])
    assert [u.text for u in session.transcript.utterances] == ["voz de 0.4 s"]
    assert not session.running
    assert not source.running


def test_live_session_doble_arranque() -> None:
    source = FakeAudioSource(Speaker.YO, [])
    session = LiveSession(
        [source], FakeVoiceActivityDetector, FakeSpeechRecognizer(), Recorder(), clock=zero
    )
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
        [good, broken := BrokenSource()],
        FakeVoiceActivityDetector,
        FakeSpeechRecognizer(),
        Recorder(),
        clock=zero,
    )
    with pytest.raises(OSError, match="dispositivo"):
        session.start()
    assert not session.running
    assert not good.running
    assert broken.stopped  # la que falló también se para
    assert len(session.transcript) == 1  # lo que ya había llegado no se pierde


def test_live_session_transcripcion_es_una_copia() -> None:
    session, _ = run([FakeAudioSource(Speaker.YO, [tone(0.2)])])
    copy = session.transcript
    copy.add(Utterance(Speaker.OTROS, "añadida fuera", 9.0, 10.0))
    assert len(session.transcript) == 1


def test_live_session_reloj_comun_ordena_fuentes_que_arrancan_tarde() -> None:
    times = iter([0.0, 1.0])  # Otros arranca en 0 s; Yo, en 1 s

    def clock() -> float:
        return next(times)

    otros = FakeAudioSource(Speaker.OTROS, [silence(0.5), tone(0.5), silence(0.1)])
    yo = FakeAudioSource(Speaker.YO, [tone(0.3), silence(0.1)])
    session = LiveSession(
        [otros, yo], FakeVoiceActivityDetector, FakeSpeechRecognizer(), Recorder(), clock=clock
    )
    session.start()
    session.stop()
    utterances = session.transcript.utterances
    assert [u.speaker for u in utterances] == [Speaker.OTROS, Speaker.YO]
    assert [u.start for u in utterances] == pytest.approx([0.5, 1.0])


def test_live_session_reloj_por_defecto_empieza_en_cero() -> None:
    source = FakeAudioSource(Speaker.YO, [tone(0.2)])
    session = LiveSession([source], FakeVoiceActivityDetector, FakeSpeechRecognizer(), Recorder())
    session.start()
    session.stop()
    (utterance,) = session.transcript.utterances
    assert 0.0 <= utterance.start < 5.0


def test_live_session_transcribe_fuera_del_hilo_de_la_fuente() -> None:
    recognizer = ThreadRecorder()
    inner = FakeAudioSource(Speaker.OTROS, [tone(0.2), silence(0.1)])
    session, _ = run([ThreadedSource(Speaker.OTROS, inner)], recognizer)
    assert recognizer.threads == {"sesion"}
    assert len(session.transcript) == 1


def test_live_session_fuente_que_falla_al_parar_no_deja_nada_a_medias(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    failing = BrokenSource(fail_start=False, fail_stop=True)
    good = FakeAudioSource(Speaker.YO, [tone(0.2)])
    session, recorder = run([failing, good])
    assert not session.running
    assert not good.running  # la siguiente se para igual
    assert len(session.transcript) == 1  # y lo pendiente se transcribe
    assert {"component": "audio_source", "error": "OSError"} in [e.params for e in recorder.errors]
    assert MEETING_TEXT not in caplog.text


def test_live_session_quien_escucha_falla_y_la_sesion_sigue(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    listener = FailingListener()
    source = FakeAudioSource(Speaker.YO, [tone(0.2), silence(0.1), tone(0.2), silence(0.1)])
    session = LiveSession(
        [source], FakeVoiceActivityDetector, FakeSpeechRecognizer(), listener, clock=zero
    )
    session.start()
    session.stop()
    assert len(session.transcript) == 2
    assert len(listener.utterances) == 2
    assert "RuntimeError" in caplog.text
    assert MEETING_TEXT not in caplog.text


def test_live_session_dos_paradas_a_la_vez_y_rearranque() -> None:
    source = FakeAudioSource(Speaker.YO, [tone(0.2), silence(0.1)])
    session = LiveSession(
        [source], FakeVoiceActivityDetector, FakeSpeechRecognizer(), Recorder(), clock=zero
    )
    session.start()
    stoppers = [threading.Thread(target=session.stop) for _ in range(4)]
    for thread in stoppers:
        thread.start()
    for thread in stoppers:
        thread.join()
    assert not session.running
    session.start()  # sin marcas de fin huérfanas: la segunda vuelta también transcribe
    session.stop()
    assert len(session.transcript) == 2


# ------------------------------------------------------------------ aviso de fuente silenciada


def chunks(seconds: float, samples: Callable[[float], Samples] = silence) -> list[Samples]:
    """Trozos de 100 ms, como los de la captura."""
    return [samples(0.1) for _ in range(round(seconds * 10))]


def faint_noise(seconds: float) -> Samples:
    rng = np.random.default_rng(7)
    return (rng.standard_normal(round(seconds * 16_000)) * 1e-5).astype(np.float32)


def test_live_session_silenciada_avisa_una_vez() -> None:
    _, recorder = run([FakeAudioSource(Speaker.OTROS, chunks(4.0))])
    assert len(recorder.warnings) == 1
    assert recorder.warnings[0].code is NoticeCode.SOURCE_SILENT
    assert recorder.warnings[0].params == {"speaker": "otros"}
    assert recorder.errors == []


def test_live_session_silencio_que_se_rompe_no_avisa() -> None:
    audio = [*chunks(2.0), tone(0.1), *chunks(2.0)]
    _, recorder = run([FakeAudioSource(Speaker.YO, audio)])
    assert recorder.warnings == []


def test_live_session_silencio_que_vuelve_avisa_otra_vez() -> None:
    audio = [*chunks(3.0), tone(0.1), *chunks(3.0)]
    _, recorder = run([FakeAudioSource(Speaker.YO, audio)])
    assert len(recorder.warnings) == 2
    assert all(w.params == {"speaker": "yo"} for w in recorder.warnings)


def test_live_session_ruido_de_sala_no_avisa() -> None:
    _, recorder = run([FakeAudioSource(Speaker.YO, chunks(5.0, faint_noise))])
    assert recorder.warnings == []


def test_live_session_silencio_cuenta_por_fuente() -> None:
    otros = FakeAudioSource(Speaker.OTROS, chunks(2.0))
    yo = FakeAudioSource(Speaker.YO, [*chunks(1.5), np.zeros(0, dtype=np.float32), *chunks(1.5)])
    _, recorder = run([otros, yo])
    assert len(recorder.warnings) == 1
    assert recorder.warnings[0].params == {"speaker": "yo"}


def test_live_session_silencio_justo_por_debajo_del_umbral() -> None:
    audio = [*chunks(2.9), np.zeros(1599, dtype=np.float32)]  # una muestra menos de 3 s
    _, recorder = run([FakeAudioSource(Speaker.YO, audio)])
    assert recorder.warnings == []


def test_live_session_loopback_sin_sonido_no_avisa() -> None:
    empty = np.zeros(0, dtype=np.float32)
    _, recorder = run(
        [FakeAudioSource(Speaker.OTROS, []), FakeAudioSource(Speaker.YO, [empty] * 50)]
    )
    assert recorder.warnings == []


def test_live_session_avisa_de_voz_en_proceso_en_orden() -> None:
    source = FakeAudioSource(Speaker.YO, [tone(0.3), silence(0.1)])
    _, recorder = run([source])
    assert recorder.events == ["pending", "utterance", "settled"]


def test_live_session_voz_en_proceso_con_fallo_del_motor() -> None:
    source = FakeAudioSource(Speaker.YO, [tone(0.3), silence(0.1), tone(0.3), silence(0.1)])
    _, recorder = run([source], FailingOnce())
    assert recorder.events == ["pending", "error", "settled", "pending", "utterance", "settled"]


class Silent:
    def info(self) -> EngineInfo:
        return EngineInfo("Mudo", "MIT")

    def transcribe(self, segment: SpeechSegment) -> str:
        return "  "


def test_live_session_voz_en_proceso_sin_texto() -> None:
    _, recorder = run([FakeAudioSource(Speaker.YO, [tone(0.3), silence(0.1)])], Silent())
    assert recorder.events == ["pending", "settled"]


def test_live_session_guarda_la_hora_de_inicio() -> None:
    begin = datetime(2026, 12, 6, 10, 30, tzinfo=timezone(timedelta(hours=1)))
    source = FakeAudioSource(Speaker.OTROS, [silence(12.0), tone(0.3), silence(0.1)])
    session = LiveSession([source], FakeVoiceActivityDetector, FakeSpeechRecognizer(), Recorder())
    assert session.started_at is None
    session.start(started_at=begin)
    session.stop()
    transcript = session.transcript
    assert transcript.started_at == begin
    assert session.started_at == begin
    first = transcript.utterances[0]
    assert transcript.wall_clock(first).strftime("%H:%M:%S") == "10:30:12"


def test_live_session_hora_por_defecto_con_zona() -> None:
    session = LiveSession([], FakeVoiceActivityDetector, FakeSpeechRecognizer(), Recorder())
    session.start()
    session.stop()
    assert session.started_at is not None
    assert session.started_at.tzinfo is not None


def test_transcript_sin_hora_no_da_reloj() -> None:
    with pytest.raises(ValueError, match="hora de inicio"):
        Transcript().wall_clock(Utterance(Speaker.YO, "hola", 0.0, 1.0))
