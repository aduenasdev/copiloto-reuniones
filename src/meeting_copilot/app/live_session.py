"""Sesión en vivo: fuentes → detector de voz → motor de voz → transcripción etiquetada."""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from meeting_copilot.core.model import AudioFrame, AudioLevel, SpeechSegment, Transcript, Utterance
from meeting_copilot.core.ports import (
    AudioSource,
    SessionListener,
    SpeechRecognizer,
    VoiceActivityDetector,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Frame:
    source: int
    frame: AudioFrame


class _Stop:
    """Marca de fin en la cola: vaciar los detectores y terminar."""


class LiveSession:
    """Une las fuentes con el motor de voz. La concurrencia vive aquí: un hilo de trabajo.

    Las fuentes solo encolan, así que su *callback* no bloquea. El hilo de trabajo pasa cada trozo
    por el detector de su fuente (uno por fuente, porque tiene estado) y transcribe la voz que sale.
    """

    def __init__(
        self,
        sources: Sequence[AudioSource],
        vad_factory: Callable[[], VoiceActivityDetector],
        recognizer: SpeechRecognizer,
        listener: SessionListener,
    ) -> None:
        self._sources = list(sources)
        self._vad_factory = vad_factory
        self._recognizer = recognizer
        self._listener = listener
        self._transcript = Transcript()
        self._lock = threading.Lock()
        self._queue: queue.Queue[_Frame | _Stop] = queue.Queue()
        self._worker: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._worker is not None

    @property
    def transcript(self) -> Transcript:
        """Copia de la transcripción hasta ahora."""
        with self._lock:
            copy = Transcript()
            for utterance in self._transcript.utterances:
                copy.add(utterance)
            return copy

    def start(self) -> None:
        if self._worker is not None:
            msg = "La sesión ya está en marcha."
            raise RuntimeError(msg)
        vads = [self._vad_factory() for _ in self._sources]
        self._worker = threading.Thread(target=self._work, args=(vads,), name="sesion", daemon=True)
        self._worker.start()
        started: list[AudioSource] = []
        try:
            for index, source in enumerate(self._sources):
                source.start(self._make_callback(index))
                started.append(source)
        except Exception:
            self._shutdown(started)
            raise

    def stop(self) -> None:
        """Para las fuentes, transcribe lo pendiente y vuelve con todo ya en la transcripción."""
        if self._worker is not None:
            self._shutdown(self._sources)

    def _shutdown(self, sources: Sequence[AudioSource]) -> None:
        for source in sources:
            source.stop()
        self._queue.put(_Stop())
        if self._worker is not None:
            self._worker.join()
        self._worker = None

    def _make_callback(self, index: int) -> Callable[[AudioFrame], None]:
        def on_frame(frame: AudioFrame) -> None:
            self._listener.on_level(AudioLevel.of(frame))
            self._queue.put(_Frame(index, frame))

        return on_frame

    def _work(self, vads: list[VoiceActivityDetector]) -> None:
        while True:
            item = self._queue.get()
            if isinstance(item, _Stop):
                for vad in vads:
                    self._detect(vad.flush)
                return
            vad = vads[item.source]
            self._detect(lambda vad=vad, frame=item.frame: vad.feed(frame))

    def _detect(self, step: Callable[[], list[SpeechSegment]]) -> None:
        try:
            segments = step()
        except Exception as exc:
            self._report("El detector de voz", exc)
            return
        for segment in segments:
            self._transcribe(segment)

    def _transcribe(self, segment: SpeechSegment) -> None:
        try:
            text = self._recognizer.transcribe(segment).strip()
        except Exception as exc:
            self._report("El motor de voz", exc)
            return
        if not text:
            return
        utterance = Utterance(segment.speaker, text, segment.start, segment.end)
        with self._lock:
            self._transcript.add(utterance)
        self._listener.on_utterance(utterance)

    def _report(self, component: str, exc: Exception) -> None:
        # Solo el tipo: el mensaje de una excepción podría llevar texto de la reunión.
        kind = type(exc).__name__
        logger.warning("%s falló con un trozo: %s", component, kind)
        self._listener.on_error(f"{component} falló con un trozo ({kind}). La sesión sigue.")
