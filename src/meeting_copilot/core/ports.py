"""Puertos: lo que la aplicación necesita del exterior. Cada adaptador cumple uno por su forma."""

from __future__ import annotations

from collections.abc import Callable, Generator, Sequence
from pathlib import Path
from typing import Protocol

from meeting_copilot.core.model import (
    AudioDevice,
    AudioFrame,
    AudioLevel,
    ChatMessage,
    EngineInfo,
    EngineKind,
    EngineOption,
    Meeting,
    MeetingSummary,
    Notice,
    Settings,
    Speaker,
    SpeechSegment,
    Utterance,
)

FrameCallback = Callable[[AudioFrame], None]
Clock = Callable[[], float]
"""Reloj de la sesión: segundos desde que empezó, el mismo para todas las fuentes."""


class AudioSource(Protocol):
    """Una fuente de audio (micrófono o salida). Entrega trozos de 16 kHz mono por *callback*."""

    @property
    def speaker(self) -> Speaker: ...

    def start(self, on_frame: FrameCallback, clock: Clock) -> None:
        """Empieza a entregar trozos. `on_frame` puede llegar desde otro hilo y no debe bloquear.

        `AudioFrame.start` se pone con `clock`, que comparten todas las fuentes de la sesión. El
        *loopback* no entrega nada mientras no suena nada: contar muestras desde el arranque se
        desfasa, así que la hora sale del reloj y no de la cuenta.
        """
        ...

    def stop(self) -> None:
        """Deja de entregar trozos. Al volver, no habrá más llamadas a `on_frame`."""
        ...


class AudioDevices(Protocol):
    """Los micrófonos y salidas del equipo, y la fuente de cada uno."""

    def devices(self) -> list[AudioDevice]:
        """Micrófonos y salidas, con como mucho un predeterminado de cada tipo."""
        ...

    def open(self, device: AudioDevice) -> AudioSource:
        """Fuente del dispositivo, con el hablante de su tipo (`speaker_for`).

        Busca el dispositivo por tipo y nombre al abrirlo; si ya no está, lanza `AudioDeviceError`.
        """
        ...


class VoiceActivityDetector(Protocol):
    """Separa la voz del silencio en el audio de una sola fuente. Tiene estado: uno por fuente."""

    def feed(self, frame: AudioFrame) -> list[SpeechSegment]:
        """Recibe un trozo y devuelve los trozos de voz que ya están cerrados por una pausa."""
        ...

    def flush(self) -> list[SpeechSegment]:
        """Devuelve la voz pendiente, aunque no haya terminado en una pausa, y vuelve a empezar."""
        ...


class SpeechRecognizer(Protocol):
    """Motor de voz local: convierte un trozo de voz en texto."""

    def info(self) -> EngineInfo: ...

    def transcribe(self, segment: SpeechSegment) -> str:
        """Texto del trozo. Puede ser vacío si no entiende nada. Bloquea mientras transcribe."""
        ...


class TextGenerator(Protocol):
    """Modelo de texto local (fase 2)."""

    def info(self) -> EngineInfo: ...

    def stream(self, messages: Sequence[ChatMessage]) -> Generator[str, None, None]:
        """Entrega la respuesta a trozos mientras se genera.

        Para cancelar, quien consume deja de leer y llama a `close()` desde su propio hilo (un
        generador no se puede cerrar desde otro hilo mientras espera). El adaptador libera la
        conexión en su `finally`.
        """
        ...

    def abort(self) -> None:
        """Corta las respuestas en curso. Se llama desde otro hilo, mientras `stream` espera.

        Un `stream` cortado termina pronto, con o sin excepción, y el servidor deja de generar.
        Sin respuestas en curso, no hace nada.
        """
        ...


class EngineCatalog(Protocol):
    """Los motores registrados de cada tipo, si se pueden usar aquí, y cada motor ya construido."""

    def engines(self, kind: EngineKind) -> list[EngineOption]:
        """Motores de ese tipo, con los reales delante y los falsos al final."""
        ...

    def detector(self, name: str) -> VoiceActivityDetector:
        """Un detector nuevo (tiene estado: uno por fuente). Lanza `EngineUnavailableError`."""
        ...

    def recognizer(self, name: str) -> SpeechRecognizer:
        """El motor de voz. Lanza `EngineUnavailableError` si no se puede cargar."""
        ...

    def generator(self, name: str) -> TextGenerator:
        """El modelo de texto. Lanza `EngineUnavailableError` si no está registrado."""
        ...


class SettingsStore(Protocol):
    """Dónde vive la configuración. Solo guarda preferencias, nunca texto de una reunión."""

    def load(self) -> Settings | None:
        """La configuración guardada, `None` si no hay ninguna o `SettingsError` si no se lee."""
        ...

    def save(self, settings: Settings) -> None: ...


class MeetingArchive(Protocol):
    """Reuniones guardadas: solo texto. Solo se escribe cuando el usuario lo pide (ADR 0007)."""

    def save(self, meeting: Meeting, folder: Path) -> Path:
        """Guarda la reunión y devuelve su fichero. Si `meeting.path` existe, lo sobrescribe."""
        ...

    def summaries(self, folder: Path) -> list[MeetingSummary]:
        """Reuniones de la carpeta, de la más nueva a la más vieja; las ilegibles, sin título."""
        ...

    def load(self, path: Path) -> Meeting:
        """La reunión completa. Lanza `MeetingFormatError` si el fichero no se entiende."""
        ...

    def delete(self, path: Path) -> None: ...


class SessionListener(Protocol):
    """Quien sigue la sesión (la interfaz). Se le llama desde otros hilos: no debe bloquear."""

    def on_utterance(self, utterance: Utterance) -> None: ...

    def on_level(self, level: AudioLevel) -> None: ...

    def on_pending(self, speaker: Speaker, start: float, duration: float) -> None:
        """Un trozo de voz empieza a transcribirse. Siempre le sigue `on_settled`."""
        ...

    def on_settled(self, speaker: Speaker, start: float) -> None:
        """El motor terminó con el trozo que empezaba en `start`: con texto, vacío o con fallo."""
        ...

    def on_error(self, notice: Notice) -> None:
        """Error sin datos de la reunión: nunca lleva texto ni audio."""
        ...

    def on_warning(self, notice: Notice) -> None:
        """Aviso sin datos de la reunión (por ejemplo, una fuente silenciada). No es un fallo."""
        ...
