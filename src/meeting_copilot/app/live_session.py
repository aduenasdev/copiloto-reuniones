"""Sesión en vivo: fuentes → detector de voz → motor de voz → transcripción etiquetada."""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from meeting_copilot.core.model import (
    SAMPLE_RATE,
    AudioFrame,
    AudioLevel,
    Component,
    Notice,
    NoticeCode,
    SpeechSegment,
    Transcript,
    Utterance,
)
from meeting_copilot.core.ports import (
    AudioSource,
    Clock,
    SessionListener,
    SpeechRecognizer,
    VoiceActivityDetector,
)

logger = logging.getLogger(__name__)

SILENCE_WARNING_S = 3.0
"""Segundos seguidos de silencio absoluto (todo ceros) antes de avisar de una fuente silenciada."""


@dataclass(frozen=True, slots=True)
class _Frame:
    source: int
    frame: AudioFrame


class _SilenceWatch:
    """Cuenta, para una fuente, las muestras seguidas de trozos todo a cero."""

    def __init__(self) -> None:
        self.samples = 0  # en muestras, no en segundos: sumar 0,1 treinta veces no da 3,0
        self.warned = False

    def feed(self, frame: AudioFrame) -> bool:
        """Si con este trozo toca avisar (una vez por tramo de silencio)."""
        if len(frame.samples) == 0:
            return False
        if frame.samples.any():
            self.samples, self.warned = 0, False
            return False
        self.samples += len(frame.samples)
        if self.samples >= SILENCE_WARNING_S * SAMPLE_RATE and not self.warned:
            self.warned = True
            return True
        return False


class _Stop:
    """Marca de fin en la cola: vaciar los detectores y terminar."""


class LiveSession:
    """Une las fuentes con el motor de voz. La concurrencia vive aquí: un hilo de trabajo.

    Las fuentes solo encolan, así que su *callback* no bloquea. El hilo de trabajo pasa cada trozo
    por el detector de su fuente (uno por fuente, porque tiene estado) y transcribe la voz que sale.
    Todas las fuentes ponen la hora con el mismo reloj de la sesión, así que Yo y Otros se ordenan
    bien aunque arranquen en momentos distintos.

    Nada de lo que falle fuera (una fuente, el detector, el motor o quien escucha) deja la sesión a
    medias: se avisa, se registra solo el tipo del error y la sesión sigue o se para entera.
    """

    def __init__(
        self,
        sources: Sequence[AudioSource],
        vad_factory: Callable[[], VoiceActivityDetector],
        recognizer: SpeechRecognizer,
        listener: SessionListener,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._sources = list(sources)
        self._vad_factory = vad_factory
        self._recognizer = recognizer
        self._listener = listener
        self._fixed_clock = clock
        self._transcript = Transcript()
        self._lock = threading.Lock()  # protege la transcripción
        self._state = threading.Lock()  # start() y stop() no se pisan
        self._queue: queue.Queue[_Frame | _Stop] = queue.Queue()
        self._worker: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._worker is not None

    @property
    def started_at(self) -> datetime | None:
        """Fecha y hora, con zona horaria, en que empezó; `None` si no ha empezado nunca."""
        with self._lock:
            return self._transcript.started_at

    @property
    def transcript(self) -> Transcript:
        """Copia de la transcripción hasta ahora."""
        with self._lock:
            return self._transcript.copy()

    def start(self, started_at: datetime | None = None) -> None:
        """Empieza. `started_at` es la hora de inicio de la reunión; por defecto, la de ahora."""
        with self._state:
            if self._worker is not None:
                msg = "La sesión ya está en marcha."
                raise RuntimeError(msg)
            clock = self._fixed_clock or _clock_from_now()
            with self._lock:
                self._transcript.started_at = started_at or _local_now()
            self._queue = queue.Queue()
            vads = [self._vad_factory() for _ in self._sources]
            self._worker = threading.Thread(
                target=self._work, args=(vads,), name="sesion", daemon=True
            )
            self._worker.start()
            for index, source in enumerate(self._sources):
                try:
                    source.start(self._make_callback(index), clock)
                except Exception:
                    # También la que falló: un arranque a medias puede dejar un flujo abierto.
                    self._shutdown(self._sources[: index + 1])
                    raise

    def stop(self) -> None:
        """Para las fuentes, transcribe lo pendiente y vuelve con todo ya en la transcripción."""
        with self._state:
            if self._worker is not None:
                self._shutdown(self._sources)

    def _shutdown(self, sources: Sequence[AudioSource]) -> None:
        """Para todas las fuentes aunque alguna falle, y espera al hilo de trabajo."""
        for source in sources:
            try:
                source.stop()
            except Exception as exc:
                self._report(Component.AUDIO_SOURCE, exc)
        self._queue.put(_Stop())
        if self._worker is not None:
            self._worker.join()
        self._worker = None

    def _make_callback(self, index: int) -> Callable[[AudioFrame], None]:
        def on_frame(frame: AudioFrame) -> None:
            self._notify(self._listener.on_level, AudioLevel.of(frame))
            self._queue.put(_Frame(index, frame))

        return on_frame

    def _work(self, vads: list[VoiceActivityDetector]) -> None:
        watches = [_SilenceWatch() for _ in vads]
        while True:
            item = self._queue.get()
            if isinstance(item, _Stop):
                for vad in vads:
                    self._detect(vad.flush)
                return
            if watches[item.source].feed(item.frame):
                self._warn_silence(item.frame)
            vad = vads[item.source]
            self._detect(lambda vad=vad, frame=item.frame: vad.feed(frame))

    def _detect(self, step: Callable[[], list[SpeechSegment]]) -> None:
        try:
            segments = step()
        except Exception as exc:
            self._report(Component.DETECTOR, exc)
            return
        for segment in segments:
            self._transcribe(segment)

    def _transcribe(self, segment: SpeechSegment) -> None:
        speaker, start = segment.speaker, segment.start
        duration = segment.end - segment.start
        self._notify(lambda _: self._listener.on_pending(speaker, start, duration), None)
        try:
            text = self._recognizer.transcribe(segment).strip()
        except Exception as exc:
            self._report(Component.RECOGNIZER, exc)
            text = ""
        if text:
            utterance = Utterance(speaker, text, start, segment.end)
            with self._lock:
                self._transcript.add(utterance)
            self._notify(self._listener.on_utterance, utterance)
        self._notify(lambda _: self._listener.on_settled(speaker, start), None)

    def _warn_silence(self, frame: AudioFrame) -> None:
        logger.info("La fuente %s solo entrega silencio absoluto", frame.speaker.value)
        notice = Notice(NoticeCode.SOURCE_SILENT, {"speaker": frame.speaker.value})
        self._notify(self._listener.on_warning, notice)

    def _report(self, component: Component, exc: Exception) -> None:
        # Solo el tipo: el mensaje de una excepción podría llevar texto de la reunión.
        kind = type(exc).__name__
        logger.warning("Falló %s: %s", component.value, kind)
        notice = Notice(NoticeCode.COMPONENT_FAILED, {"component": component.value, "error": kind})
        self._notify(self._listener.on_error, notice)

    def _notify[T](self, callback: Callable[[T], None], value: T) -> None:
        """Avisa a quien escucha. Si falla, se registra el tipo y la sesión sigue."""
        try:
            callback(value)
        except Exception as exc:
            logger.warning("Quien escucha la sesión falló: %s", type(exc).__name__)


def _local_now() -> datetime:
    return datetime.now().astimezone().replace(microsecond=0)


def _clock_from_now() -> Clock:
    origin = time.monotonic()
    return lambda: time.monotonic() - origin
