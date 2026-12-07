"""Detector de voz Silero en streaming, con `silero_vad.onnx` y onnxruntime.

Spec `deteccion-de-voz`.

Tres piezas:

- `Segmenter` decide los cortes a partir de una probabilidad de voz por ventana de 32 ms. Es lógica
  pura: las pruebas le dan probabilidades inventadas.
- `SileroModel` ejecuta el modelo. No guarda estado: lo lleva cada detector, así que un modelo
  sirve a las dos fuentes.
- `SileroDetector` cumple el puerto `VoiceActivityDetector`: junta las muestras en ventanas, lleva
  el contexto y el estado del modelo, y la hora del reloj de la sesión.

El modelo se carga solo de una carpeta ya verificada (ADR 0006), que da `bootstrap`. Antes de
importar onnxruntime se apaga su telemetría (ADR 0010). Este módulo no descarga nada.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from meeting_copilot.core.errors import EngineUnavailableError
from meeting_copilot.core.model import (
    SAMPLE_RATE,
    AudioFrame,
    Notice,
    NoticeCode,
    Samples,
    Speaker,
    SpeechSegment,
)

WINDOW = 512
"""Muestras nuevas por ventana del modelo (32 ms a 16 kHz)."""
CONTEXT = 64
"""Muestras de la ventana anterior que el modelo recibe delante de cada ventana."""
THRESHOLD = 0.5
"""Probabilidad desde la que hay voz."""
NEG_THRESHOLD = 0.35
"""Probabilidad por debajo de la que empieza a contar la pausa (umbral menos 0,15, como Silero)."""
PAUSE_S = 0.7
"""Pausa que cierra un trozo."""
MIN_SPEECH_S = 0.25
"""La voz más corta que se entrega; menos suele ser un golpe o un clic."""
PAD_S = 0.1
"""Margen antes y después de la voz."""
MAX_S = 15.0
"""Ningún trozo pasa de aquí."""
SEARCH_S = 3.0
"""Al llegar al máximo, se corta por la ventana más callada de estos últimos segundos."""
PAD = round(PAD_S * SAMPLE_RATE)
GAP_S = 0.1
"""Un hueco mayor entre dos trozos de audio es silencio: la salida solo entrega mientras suena."""

TELEMETRY_ENV = "ORT_DISABLE_TELEMETRY"
MODEL_FILE = "silero_vad.onnx"
LABEL = "Silero VAD"
DOWNLOAD_COMMAND = "just modelos descargar silero"
INPUTS = frozenset({"input", "state", "sr"})
OUTPUTS = frozenset({"output", "stateN"})

type State = npt.NDArray[np.float32]


def missing_model(reason: str) -> EngineUnavailableError:
    """El error de «falta el modelo», con la orden que lo arregla."""
    notice = Notice(NoticeCode.MODEL_MISSING, {"name": LABEL, "command": DOWNLOAD_COMMAND})
    message = f"{LABEL}: {reason}. Descárgalo con `{DOWNLOAD_COMMAND}`."
    return EngineUnavailableError(message, notice)


# ------------------------------------------------------------------ cortes


@dataclass(slots=True)
class _Window:
    samples: Samples
    start: float
    prob: float

    @property
    def duration(self) -> float:
        return len(self.samples) / SAMPLE_RATE


@dataclass(frozen=True, slots=True)
class Cut:
    """Un trozo de voz entregado: su inicio en el reloj de la sesión y sus muestras."""

    start: float
    samples: Samples


@dataclass(slots=True)
class Segmenter:
    """Decide dónde empieza y acaba la voz a partir de una probabilidad por ventana.

    Fuera de la voz guarda las últimas ventanas (`PAD_S`) para el margen de delante. Dentro, junta
    las ventanas y cuenta la pausa: con `PAUSE_S` seguidos sin voz, cierra el trozo.
    """

    _before: list[_Window] = field(default_factory=list[_Window])
    _voice: list[_Window] = field(default_factory=list[_Window])
    _silence: float = 0.0
    _continued: bool = False
    """El trozo en curso sigue a un corte de `MAX_S`: no se descarta aunque sea corto."""

    def push(self, samples: Samples, start: float, prob: float) -> list[Cut]:
        window = _Window(samples, start, prob)
        if not self._voice:
            if prob >= THRESHOLD:
                self._voice = [*_keep_last(self._before, PAD), window]
                self._before = []
                self._silence = 0.0
                self._continued = False
                return []
            self._before = _last([*self._before, window], PAD_S)
            return []
        self._voice.append(window)
        if prob >= THRESHOLD:
            self._silence = 0.0
        elif prob < NEG_THRESHOLD or self._silence > 0:
            self._silence += window.duration
        if self._silence >= PAUSE_S:
            return self._close()
        if _duration(self._voice) >= MAX_S:
            return self._split()
        return []

    def gap(self, seconds: float) -> list[Cut]:
        """Tiempo sin audio entre dos trozos: cuenta como pausa. El margen de delante ya no vale."""
        cuts: list[Cut] = []
        if self._voice:
            self._silence += seconds
            if self._silence >= PAUSE_S:
                cuts = self._close()
        self._before = []
        return cuts

    def flush(self) -> list[Cut]:
        """La voz pendiente, aunque no haya acabado en una pausa, y vuelve a empezar."""
        cuts = self._close() if self._voice else []
        self._before = []
        self._silence = 0.0
        return cuts

    def _close(self) -> list[Cut]:
        """Cierra el trozo: la voz, con su margen de delante, y `PAD_S` de la pausa detrás."""
        windows = self._voice
        self._voice = []
        self._silence = 0.0
        last_voiced = _last_voiced(windows)
        if last_voiced < 0:  # lo que quedó tras partir un trozo largo no tenía voz
            self._before = _last(windows, PAD_S)
            return []
        voice = windows[: last_voiced + 1]
        tail, rest = _split_at(windows[last_voiced + 1 :], PAD)
        self._before = _last(rest, PAD_S)
        if _voice_span(voice) < MIN_SPEECH_S and not self._continued:
            return []
        return [_cut([*voice, *tail])]

    def _split(self) -> list[Cut]:
        """Trozo demasiado largo: corta por la ventana más callada de los últimos `SEARCH_S`."""
        windows = self._voice
        first = len(windows)
        span = 0.0
        while first > 1 and span < SEARCH_S:
            first -= 1
            span += windows[first].duration
        quietest = min(range(first, len(windows)), key=lambda i: windows[i].prob)
        cut = _cut(windows[: quietest + 1])
        self._voice = windows[quietest + 1 :]
        self._continued = True
        return [cut]


def _duration(windows: Sequence[_Window]) -> float:
    return sum(w.duration for w in windows)


def _last(windows: list[_Window], seconds: float) -> list[_Window]:
    """Las últimas ventanas que suman al menos `seconds` (o todas)."""
    total = 0.0
    index = len(windows)
    while index > 0 and total < seconds:
        index -= 1
        total += windows[index].duration
    return windows[index:]


def _split_at(windows: Sequence[_Window], samples: int) -> tuple[list[_Window], list[_Window]]:
    """Las primeras `samples` muestras y el resto, partiendo una ventana si hace falta."""
    head: list[_Window] = []
    for index, window in enumerate(windows):
        if samples <= 0:
            return head, list(windows[index:])
        if len(window.samples) <= samples:
            head.append(window)
            samples -= len(window.samples)
            continue
        later = window.start + samples / SAMPLE_RATE
        head.append(_Window(window.samples[:samples], window.start, window.prob))
        return head, [_Window(window.samples[samples:], later, window.prob), *windows[index + 1 :]]
    return head, []


def _keep_last(windows: Sequence[_Window], samples: int) -> list[_Window]:
    """Las últimas `samples` muestras, partiendo la primera ventana si hace falta."""
    total = sum(len(w.samples) for w in windows)
    return _split_at(windows, max(total - samples, 0))[1]


def _last_voiced(windows: Sequence[_Window]) -> int:
    """La última ventana con voz, o -1 si no hay ninguna."""
    return max((i for i, w in enumerate(windows) if w.prob >= THRESHOLD), default=-1)


def _voice_span(windows: Sequence[_Window]) -> float:
    """De la primera a la última ventana con voz, sin los márgenes."""
    voiced = [i for i, w in enumerate(windows) if w.prob >= THRESHOLD]
    return _duration(windows[voiced[0] : voiced[-1] + 1]) if voiced else 0.0


def _cut(windows: Sequence[_Window]) -> Cut:
    return Cut(windows[0].start, np.concatenate([w.samples for w in windows]))


# ------------------------------------------------------------------ modelo


class Scorer(Protocol):
    """Probabilidad de voz de una ventana (`CONTEXT + WINDOW` muestras) y el estado siguiente."""

    def new_state(self) -> State: ...

    def score(self, window: Samples, state: State) -> tuple[float, State]: ...


class SileroModel:
    """`silero_vad.onnx` en onnxruntime, en CPU y con un hilo. Sin estado propio."""

    def __init__(self, folder: Path) -> None:
        os.environ[TELEMETRY_ENV] = "1"  # antes de importar onnxruntime (ADR 0010)
        import onnxruntime as ort  # noqa: PLC0415 - solo al cargar un modelo

        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        try:
            self._session = ort.InferenceSession(
                str(folder / MODEL_FILE), sess_options=options, providers=["CPUExecutionProvider"]
            )
        except Exception as exc:  # onnxruntime lanza sus propias clases, derivadas de Exception
            raise missing_model(f"no se pudo cargar el modelo ({type(exc).__name__})") from exc
        inputs = frozenset(i.name for i in self._session.get_inputs())
        outputs = frozenset(o.name for o in self._session.get_outputs())
        if inputs != INPUTS or not outputs >= OUTPUTS:
            raise missing_model("el modelo no tiene las entradas y salidas de Silero")
        self._rate = np.array(SAMPLE_RATE, dtype=np.int64)

    def new_state(self) -> State:
        return np.zeros((2, 1, 128), dtype=np.float32)

    def score(self, window: Samples, state: State) -> tuple[float, State]:
        feed: dict[str, Any] = {"input": window[np.newaxis, :], "state": state, "sr": self._rate}
        output, new_state = self._session.run(["output", "stateN"], feed)
        return float(np.asarray(output).reshape(-1)[0]), np.asarray(new_state, dtype=np.float32)


# ------------------------------------------------------------------ puerto


class SileroDetector:
    """Puerto `VoiceActivityDetector` con Silero. Uno por fuente: tiene estado."""

    def __init__(self, model: Scorer) -> None:
        self.model = model
        self._segmenter = Segmenter()
        self._speaker: Speaker | None = None
        self._pending = np.zeros(0, dtype=np.float32)
        self._pending_start = 0.0
        self._last_end: float | None = None
        self._reset_model()

    def feed(self, frame: AudioFrame) -> list[SpeechSegment]:
        self._speaker = frame.speaker
        cuts: list[Cut] = []
        if self._last_end is not None and frame.start - self._last_end > GAP_S:
            # Hueco: lo que quedaba a medias se puntúa como última ventana, y el audio vuelve a
            # empezar con la hora del trozo nuevo.
            if len(self._pending):
                cuts += self._window(self._pending)
            self._pending = np.zeros(0, dtype=np.float32)
            self._reset_model()
            cuts += self._segmenter.gap(frame.start - self._last_end)
        # La hora sale siempre del reloj de la sesión: si falta un poco de audio (menos de
        # `GAP_S`), se reparte detrás de lo pendiente en lugar de acumularse como deriva.
        self._pending_start = frame.start - len(self._pending) / SAMPLE_RATE
        self._pending = np.concatenate([self._pending, frame.samples])
        self._last_end = frame.end
        while len(self._pending) >= WINDOW:
            cuts += self._window(self._pending[:WINDOW])
            self._pending = self._pending[WINDOW:]
            self._pending_start += WINDOW / SAMPLE_RATE
        return self._segments(cuts)

    def flush(self) -> list[SpeechSegment]:
        cuts: list[Cut] = []
        if len(self._pending):
            cuts += self._window(self._pending)
        cuts += self._segmenter.flush()
        self._pending = np.zeros(0, dtype=np.float32)
        self._last_end = None
        self._reset_model()
        return self._segments(cuts)

    def _window(self, samples: Samples) -> list[Cut]:
        padded = np.zeros(CONTEXT + WINDOW, dtype=np.float32)
        padded[:CONTEXT] = self._context
        padded[CONTEXT : CONTEXT + len(samples)] = samples
        prob, self._state = self.model.score(padded, self._state)
        self._context = padded[-CONTEXT:].copy()
        return self._segmenter.push(samples.copy(), self._pending_start, prob)

    def _reset_model(self) -> None:
        self._state = self.model.new_state()
        self._context = np.zeros(CONTEXT, dtype=np.float32)

    def _segments(self, cuts: list[Cut]) -> list[SpeechSegment]:
        speaker = self._speaker
        if speaker is None:
            return []
        return [SpeechSegment(speaker, cut.samples, cut.start) for cut in cuts]
