"""Tipos del dominio: audio, voz, frases y mensajes. Sin E/S."""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np
import numpy.typing as npt

SAMPLE_RATE = 16_000
"""Frecuencia de todo el audio dentro de la aplicación. La captura remuestrea a esta."""

Samples = npt.NDArray[np.float32]


class Speaker(StrEnum):
    """Quién habla, según la fuente: el micrófono es Yo y la salida de audio, Otros."""

    YO = "yo"
    OTROS = "otros"


def _check_samples(samples: Samples) -> None:
    if samples.ndim != 1 or samples.dtype != np.float32:
        msg = (
            "El audio debe ser float32 en una dimensión; "
            f"llegó {samples.dtype} con forma {samples.shape}."
        )
        raise ValueError(msg)


@dataclass(frozen=True, slots=True, eq=False)
class AudioFrame:
    """Trozo de audio de 16 kHz mono de una fuente. `start`: segundos en el reloj de la sesión."""

    speaker: Speaker
    samples: Samples
    start: float

    def __post_init__(self) -> None:
        _check_samples(self.samples)

    @property
    def duration(self) -> float:
        return len(self.samples) / SAMPLE_RATE

    @property
    def end(self) -> float:
        return self.start + self.duration


@dataclass(frozen=True, slots=True, eq=False)
class SpeechSegment:
    """Voz de un hablante entre dos pausas, lista para transcribir."""

    speaker: Speaker
    samples: Samples
    start: float

    def __post_init__(self) -> None:
        _check_samples(self.samples)

    @property
    def end(self) -> float:
        return self.start + len(self.samples) / SAMPLE_RATE


@dataclass(frozen=True, slots=True)
class Utterance:
    """Una frase transcrita."""

    speaker: Speaker
    text: str
    start: float
    end: float


@dataclass(slots=True)
class Transcript:
    """Frases de la reunión, siempre ordenadas por su inicio."""

    _utterances: list[Utterance] = field(default_factory=list[Utterance])

    def add(self, utterance: Utterance) -> None:
        bisect.insort_right(self._utterances, utterance, key=lambda u: u.start)

    def copy(self) -> Transcript:
        return Transcript(list(self._utterances))

    @property
    def utterances(self) -> tuple[Utterance, ...]:
        return tuple(self._utterances)

    def __len__(self) -> int:
        return len(self._utterances)


@dataclass(frozen=True, slots=True)
class AudioLevel:
    """Nivel de un trozo de audio, entre 0 y 1 (valor eficaz)."""

    speaker: Speaker
    rms: float

    @staticmethod
    def of(frame: AudioFrame) -> AudioLevel:
        if len(frame.samples) == 0:
            return AudioLevel(frame.speaker, 0.0)
        rms = float(np.sqrt(np.mean(np.square(frame.samples, dtype=np.float64))))
        return AudioLevel(frame.speaker, min(rms, 1.0))


@dataclass(frozen=True, slots=True)
class EngineInfo:
    """Qué motor es: se muestra en el panel y se cita en `docs/licencias.md`."""

    name: str
    license: str
    languages: tuple[str, ...] = ()


class Role(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """Un mensaje para el modelo de texto."""

    role: Role
    content: str
