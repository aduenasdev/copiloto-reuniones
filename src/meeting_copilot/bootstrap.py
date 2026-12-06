"""Raíz de composición: elige los adaptadores por nombre, los construye y los inyecta.

Es el único módulo que conoce a la vez `adapters` y `app`. Cambiar de motor de voz o de modelo de
texto es cambiar un nombre en `EngineChoice`: ni `app` ni `ui` se tocan. Un motor nuevo se añade a
su registro.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from meeting_copilot.adapters.asr.fake import FakeSpeechRecognizer
from meeting_copilot.adapters.llm.fake import FakeTextGenerator
from meeting_copilot.adapters.vad.fake import FakeVoiceActivityDetector
from meeting_copilot.app.live_session import LiveSession
from meeting_copilot.core.ports import (
    AudioSource,
    SessionListener,
    SpeechRecognizer,
    TextGenerator,
    VoiceActivityDetector,
)

DETECTORS: Mapping[str, Callable[[], VoiceActivityDetector]] = {
    "fake": FakeVoiceActivityDetector,
}
RECOGNIZERS: Mapping[str, Callable[[], SpeechRecognizer]] = {
    "fake": FakeSpeechRecognizer,
}
GENERATORS: Mapping[str, Callable[[], TextGenerator]] = {
    "fake": FakeTextGenerator,
}


@dataclass(frozen=True, slots=True)
class EngineChoice:
    """Qué adaptador usar en cada puerto. Más adelante se leerá de la configuración."""

    vad: str = "fake"
    asr: str = "fake"
    llm: str = "fake"


def pick[T](registry: Mapping[str, Callable[[], T]], kind: str, name: str) -> Callable[[], T]:
    """Fábrica registrada con `name`, o un error que da los nombres válidos."""
    try:
        return registry[name]
    except KeyError:
        valid = ", ".join(sorted(registry))
        msg = f"No hay ningún {kind} llamado «{name}». Disponibles: {valid}."
        raise ValueError(msg) from None


def build_live_session(
    sources: Sequence[AudioSource],
    listener: SessionListener,
    choice: EngineChoice | None = None,
) -> LiveSession:
    choice = choice or EngineChoice()
    vad_factory = pick(DETECTORS, "detector de voz", choice.vad)
    recognizer = pick(RECOGNIZERS, "motor de voz", choice.asr)()
    return LiveSession(sources, vad_factory, recognizer, listener)


def build_text_generator(choice: EngineChoice | None = None) -> TextGenerator:
    choice = choice or EngineChoice()
    return pick(GENERATORS, "modelo de texto", choice.llm)()
