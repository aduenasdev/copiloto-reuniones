"""Puertos: lo que la aplicación necesita del exterior. Cada adaptador cumple uno por su forma."""

from __future__ import annotations

from collections.abc import Callable, Generator, Sequence
from pathlib import Path
from typing import Protocol

from meeting_copilot.core.model import (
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


class AudioSource(Protocol):
    """Una fuente de audio (micrófono o salida). Entrega trozos de 16 kHz mono por *callback*."""

    @property
    def speaker(self) -> Speaker: ...

    def start(self, on_frame: FrameCallback) -> None:
        """Empieza a entregar trozos. `on_frame` puede llegar desde otro hilo y no debe bloquear."""
        ...

    def stop(self) -> None:
        """Deja de entregar trozos. Al volver, no habrá más llamadas a `on_frame`."""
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
        """Entrega la respuesta a trozos mientras se genera. Para cancelar, se llama a `close()`."""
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
