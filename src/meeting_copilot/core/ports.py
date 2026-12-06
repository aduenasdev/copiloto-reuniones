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
    Speaker,
    SpeechSegment,
    Transcript,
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


class TranscriptSink(Protocol):
    """Dónde se guarda la transcripción. Solo se llama cuando el usuario pulsa Guardar."""

    def save(self, transcript: Transcript, destination: Path) -> None: ...


class SessionListener(Protocol):
    """Quien sigue la sesión (la interfaz). Se le llama desde otros hilos: no debe bloquear."""

    def on_utterance(self, utterance: Utterance) -> None: ...

    def on_level(self, level: AudioLevel) -> None: ...

    def on_error(self, message: str) -> None:
        """Error sin datos de la reunión: nunca lleva texto ni audio."""
        ...

    def on_warning(self, message: str) -> None:
        """Aviso sin datos de la reunión (por ejemplo, una fuente silenciada). No es un fallo."""
        ...
