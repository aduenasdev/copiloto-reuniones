"""Tipos del dominio: audio, voz, frases y mensajes. Sin E/S."""

from __future__ import annotations

import bisect
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path

import numpy as np
import numpy.typing as npt

SAMPLE_RATE = 16_000
"""Frecuencia de todo el audio dentro de la aplicación. La captura remuestrea a esta."""

Samples = npt.NDArray[np.float32]


class Speaker(StrEnum):
    """Quién habla, según la fuente: el micrófono es Yo y la salida de audio, Otros."""

    YO = "yo"
    OTROS = "otros"


class DeviceKind(StrEnum):
    """Tipo de dispositivo de audio: de él sale el hablante de su fuente."""

    MICROFONO = "micrófono"
    SALIDA = "salida"

    @property
    def with_article(self) -> str:
        """«el micrófono» o «la salida», para los mensajes."""
        return "el micrófono" if self is DeviceKind.MICROFONO else "la salida"

    @property
    def default_label(self) -> str:
        """«predeterminado» o «predeterminada», según el género."""
        return "predeterminado" if self is DeviceKind.MICROFONO else "predeterminada"


def speaker_for(kind: DeviceKind) -> Speaker:
    """El micrófono es Yo; lo que suena por la salida, Otros."""
    return Speaker.YO if kind is DeviceKind.MICROFONO else Speaker.OTROS


@dataclass(frozen=True, slots=True)
class AudioDevice:
    """Un micrófono o una salida. Lo identifica el nombre: el índice cambia al enchufar."""

    name: str
    kind: DeviceKind
    is_default: bool = False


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
    """Frases de la reunión, siempre ordenadas por su inicio.

    `started_at`: fecha y hora, con zona horaria, en que empezó la reunión. La hora de reloj de una
    frase es `started_at` más su inicio (`wall_clock`).
    """

    _utterances: list[Utterance] = field(default_factory=list[Utterance])
    started_at: datetime | None = None

    def add(self, utterance: Utterance) -> None:
        bisect.insort_right(self._utterances, utterance, key=lambda u: u.start)

    def copy(self) -> Transcript:
        return Transcript(list(self._utterances), self.started_at)

    def wall_clock(self, utterance: Utterance) -> datetime:
        """Hora de reloj en que empieza la frase. Pide `started_at`."""
        if self.started_at is None:
            msg = "La transcripción no tiene hora de inicio."
            raise ValueError(msg)
        return self.started_at + timedelta(seconds=utterance.start)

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


class NoticeCode(StrEnum):
    """Avisos y errores que llegan a la interfaz. La interfaz pone el texto en su idioma (ADR 0008).

    Los parámetros de cada código van en `Notice.params`, siempre sin datos de la reunión.
    """

    SOURCE_SILENT = "source_silent"
    """Una fuente solo entrega ceros. Parámetros: `speaker` (un `Speaker`)."""
    COMPONENT_FAILED = "component_failed"
    """Falló una pieza y la sesión sigue. Parámetros: `component` (un `Component`) y `error`."""
    DEVICE_MISSING = "device_missing"
    """El dispositivo no está. Parámetros: `kind` (un `DeviceKind`) y `name` (vacío: ninguno)."""
    DEVICE_FAILED = "device_failed"
    """El dispositivo está pero no se abre. Parámetros: `kind`, `name` y `error`."""
    AUDIO_UNAVAILABLE = "audio_unavailable"
    """El sistema no ofrece la captura (por ejemplo, sin WASAPI). Sin parámetros."""
    ENGINE_MISSING = "engine_missing"
    """No hay ningún motor con ese nombre. Parámetros: `engine` (un `EngineKind`) y `name`."""
    MODEL_MISSING = "model_missing"
    """Falta el modelo del motor. Parámetros: `name` y `command` (la orden que lo descarga)."""
    SERVER_MISSING = "server_missing"
    """No responde el servidor local de modelos (Ollama). Parámetros: `name` (el servidor)."""
    MODEL_REMOTE = "model_remote"
    """El modelo se ejecutaría fuera del equipo («cloud»): no se usa. Parámetros: `name`."""
    SUMMARY_FAILED = "summary_failed"
    """El resumen paró con un fallo; la transcripción sigue intacta. Parámetros: `error`."""


class Component(StrEnum):
    """Pieza de la sesión que puede fallar sin pararla."""

    AUDIO_SOURCE = "audio_source"
    DETECTOR = "detector"
    RECOGNIZER = "recognizer"


@dataclass(frozen=True, slots=True)
class Notice:
    """Un aviso con su código y sus parámetros, para que la interfaz lo diga en su idioma."""

    code: NoticeCode
    params: Mapping[str, str] = field(default_factory=dict[str, str])


def missing(device: AudioDevice) -> Notice:
    """Aviso de que el dispositivo no está."""
    return Notice(NoticeCode.DEVICE_MISSING, {"kind": device.kind.value, "name": device.name})


class EngineKind(StrEnum):
    """Tipo de motor que se elige en la configuración."""

    DETECTOR = "detector"
    RECOGNIZER = "recognizer"
    GENERATOR = "generator"


@dataclass(frozen=True, slots=True)
class EngineOption:
    """Un motor registrado, para el selector: su nombre, si se puede usar aquí y, si no, por qué.

    `fake` marca los motores de prueba: salen en el selector, pero nunca son el predeterminado de un
    modelo de texto (se resumiría con un texto inventado).
    """

    name: str
    label: str
    available: bool = True
    reason: Notice | None = None
    fake: bool = False


class ThemeChoice(StrEnum):
    """Tema del panel: el de Windows o uno forzado."""

    SYSTEM = "system"
    DARK = "dark"
    LIGHT = "light"


SYSTEM_LANGUAGE = "system"
"""Idioma «Como el sistema» en `Settings.language`. Cualquier otro valor es un código (`es`)."""
NO_GENERATOR = "none"
"""Modelo de texto «Ninguno» en `Settings.generator`: no se resume."""


@dataclass(frozen=True, slots=True)
class Settings:
    """La configuración mínima del panel: nueve campos, solo preferencias (ADR 0007).

    Los dispositivos van por nombre (el índice cambia al enchufar). Un nombre vacío es «ninguno».
    """

    microphone: str
    output: str
    detector: str
    recognizer: str
    folder: Path
    theme: ThemeChoice = ThemeChoice.SYSTEM
    language: str = SYSTEM_LANGUAGE
    always_on_top: bool = True
    generator: str = NO_GENERATOR


@dataclass(frozen=True, slots=True)
class Meeting:
    """Una reunión guardada o por guardar: solo texto y sus datos, nunca audio (ADR 0007).

    `label_me` y `label_others` son las etiquetas de los hablantes en el idioma con que se guardó.
    `path` es el fichero donde está guardada; `None` si todavía no se ha guardado.
    `summary` es el resumen en Markdown (vacío: sin resumen); `summary_model`, el modelo que lo hizo
    """

    title: str
    started_at: datetime
    duration_s: int
    microphone: str
    output: str
    detector: str
    recognizer: str
    utterances: tuple[Utterance, ...]
    language: str
    label_me: str
    label_others: str
    path: Path | None = None
    summary: str = ""
    summary_model: str = ""
    label_summary: str = ""
    label_transcript: str = ""

    def wall_clock(self, utterance: Utterance) -> datetime:
        return self.started_at + timedelta(seconds=utterance.start)


@dataclass(frozen=True, slots=True)
class MeetingSummary:
    """Lo que la lista de reuniones necesita de un fichero. Sin `title` si no se pudo leer."""

    path: Path
    title: str | None = None
    started_at: datetime | None = None
    duration_s: int = 0
    phrases: int = 0

    @property
    def readable(self) -> bool:
        return self.title is not None and self.started_at is not None
