"""Raíz de composición: elige los adaptadores por nombre, los construye y los inyecta.

Es el único módulo que conoce a la vez `adapters` y `app`. Cambiar de motor de voz o de modelo de
texto es cambiar un nombre en `EngineChoice`: ni `app` ni `ui` se tocan. Un motor nuevo se añade a
su registro.
"""

from __future__ import annotations

import functools
import os
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from meeting_copilot.adapters.asr.fake import FakeSpeechRecognizer
from meeting_copilot.adapters.asr.parakeet import LABEL as PARAKEET_LABEL
from meeting_copilot.adapters.asr.parakeet import (
    ParakeetModel,
    ParakeetRecognizer,
)
from meeting_copilot.adapters.asr.parakeet import missing_model as parakeet_missing
from meeting_copilot.adapters.audio.fake import FakeAudioDevices
from meeting_copilot.adapters.audio.wasapi import WasapiDevices
from meeting_copilot.adapters.llm.fake import FakeTextGenerator
from meeting_copilot.adapters.llm.ollama import OllamaGenerator
from meeting_copilot.adapters.models.catalog import PARAKEET_V3, SILERO, ModelSpec
from meeting_copilot.adapters.models.store import Status, models_root, ready_dir, status, verify
from meeting_copilot.adapters.settings.fake import InMemorySettings
from meeting_copilot.adapters.settings.toml_file import TomlSettings, documents_folder
from meeting_copilot.adapters.storage.fake import InMemoryArchive
from meeting_copilot.adapters.storage.markdown_archive import MarkdownArchive
from meeting_copilot.adapters.vad.fake import FakeVoiceActivityDetector
from meeting_copilot.adapters.vad.silero import (
    LABEL as SILERO_LABEL,
)
from meeting_copilot.adapters.vad.silero import (
    TELEMETRY_ENV,
    SileroDetector,
    SileroModel,
    missing_model,
)
from meeting_copilot.app.live_session import LiveSession
from meeting_copilot.app.session_setup import SessionSetup
from meeting_copilot.core.errors import EngineUnavailableError
from meeting_copilot.core.model import EngineInfo, EngineKind, EngineOption, Notice, NoticeCode
from meeting_copilot.core.ports import (
    AudioDevices,
    AudioSource,
    MeetingArchive,
    SessionListener,
    SettingsStore,
    SpeechRecognizer,
    TextGenerator,
    VoiceActivityDetector,
)

# Telemetría de onnxruntime apagada antes de que nada lo importe (ADR 0010). El adaptador lo repite
# justo antes de importarlo, por si se usa sin pasar por aquí.
os.environ[TELEMETRY_ENV] = "1"
# onnx-asr no lleva huggingface_hub (ADR 0011). Si otra librería lo trajera, que no descargue.
os.environ["HF_HUB_OFFLINE"] = "1"


def verified_folder(spec: ModelSpec, missing: Callable[[str], EngineUnavailableError]) -> Path:
    """La carpeta del modelo, solo si está completa y sus SHA-256 cuadran (ADR 0006)."""
    root = models_root()
    folder = ready_dir(spec, root)
    if folder is None:
        raise missing("no está descargado")
    if problems := verify(spec, root):
        raise missing(problems[0])
    return folder


def silero_folder() -> Path:
    return verified_folder(SILERO, missing_model)


def parakeet_folder() -> Path:
    return verified_folder(PARAKEET_V3, parakeet_missing)


_SILERO_LOCK = threading.Lock()


@functools.cache
def _load_silero(folder: Path) -> SileroModel:
    return SileroModel(folder)


def _silero_model(folder: Path) -> SileroModel:
    """Un modelo por carpeta y proceso: lo comparten los detectores de las dos fuentes. El cerrojo
    evita que dos hilos lo carguen a la vez."""
    with _SILERO_LOCK:
        return _load_silero(folder)


def silero_detector() -> VoiceActivityDetector:
    """Un detector Silero nuevo, con su propio estado, sobre el modelo compartido."""
    return SileroDetector(_silero_model(silero_folder()))


def silero_available() -> Notice | None:
    """Comprobación ligera, por existencia y tamaño; los hashes se miran al crear el detector."""
    if status(SILERO, models_root()) is Status.COMPLETO:
        return None
    return missing_model("no está descargado").notice


_PARAKEET_LOCK = threading.Lock()
_PARAKEET_MODELS: dict[Path, ParakeetModel] = {}
"""Modelos ya cargados, por carpeta. Uno por proceso en la práctica."""


def parakeet_recognizer() -> SpeechRecognizer:
    """El motor Parakeet. El modelo se carga una vez por proceso: tarda segundos y ocupa cientos
    de MB, así que una segunda reunión lo reutiliza. Los SHA-256 (650 MB) se comprueban solo antes
    de cargarlo: con el modelo ya en memoria, repetirlos solo congelaría el panel otra vez."""
    with _PARAKEET_LOCK:
        loaded = ready_dir(PARAKEET_V3, models_root())
        if loaded is not None and loaded in _PARAKEET_MODELS:
            return ParakeetRecognizer(_PARAKEET_MODELS[loaded])
        folder = parakeet_folder()
        model = _PARAKEET_MODELS.setdefault(folder, ParakeetModel(folder))
        return ParakeetRecognizer(model)


def parakeet_available() -> Notice | None:
    """Comprobación ligera, como `silero_available`."""
    if status(PARAKEET_V3, models_root()) is Status.COMPLETO:
        return None
    return parakeet_missing("no está descargado").notice


TEXT_MODEL = "qwen3.5:4b"
"""Modelo de Ollama para el resumen. Provisional hasta la medición (`resumen`, tarea 1.3)."""
TEXT_MODEL_NAME = "qwen3.5-4b"
TEXT_MODEL_INFO = EngineInfo(name="Qwen3.5 4B", license="Apache-2.0")


def text_model() -> OllamaGenerator:
    """El modelo de texto local, por Ollama en 127.0.0.1 (ADR 0012)."""
    return OllamaGenerator(TEXT_MODEL, TEXT_MODEL_INFO)


def text_model_available() -> Notice | None:
    """¿Responde Ollama y tiene el modelo, local? Espera 1 s como mucho."""
    return text_model().availability()


AUDIO_DEVICES: Mapping[str, Callable[[], AudioDevices]] = {
    "fake": FakeAudioDevices,
    "wasapi": WasapiDevices,
}
DETECTORS: Mapping[str, Callable[[], VoiceActivityDetector]] = {
    "silero": silero_detector,
    "fake": FakeVoiceActivityDetector,
}
RECOGNIZERS: Mapping[str, Callable[[], SpeechRecognizer]] = {
    "parakeet-v3": parakeet_recognizer,
    "fake": FakeSpeechRecognizer,
}
GENERATORS: Mapping[str, Callable[[], TextGenerator]] = {
    TEXT_MODEL_NAME: text_model,
    "fake": FakeTextGenerator,
}
SETTINGS_STORES: Mapping[str, Callable[[], SettingsStore]] = {
    "toml": TomlSettings,
    "memoria": InMemorySettings,
}
ARCHIVES: Mapping[str, Callable[[], MeetingArchive]] = {
    "markdown": MarkdownArchive,
    "memoria": InMemoryArchive,
}

ENGINE_LABELS: Mapping[str, str] = {
    "silero": SILERO_LABEL,
    "parakeet-v3": PARAKEET_LABEL,
    TEXT_MODEL_NAME: TEXT_MODEL_INFO.name,
    "fake": "Fake",
}
"""Nombre de cada motor en los selectores. Son nombres propios: no se traducen."""
AVAILABILITY: Mapping[str, Callable[[], Notice | None]] = {
    "silero": silero_available,
    "parakeet-v3": parakeet_available,
    TEXT_MODEL_NAME: text_model_available,
}
"""Comprobación ligera de cada motor (por ejemplo, ¿está su modelo?). Sin entrada: disponible."""
MEETINGS_FOLDER = "Copiloto de reuniones"
"""Carpeta de las reuniones dentro de Documentos (ADR 0007)."""


class RegistryCatalog:
    """Puerto `EngineCatalog` con los registros de este módulo. Los falsos van al final."""

    def __init__(
        self,
        detectors: Mapping[str, Callable[[], VoiceActivityDetector]] = DETECTORS,
        recognizers: Mapping[str, Callable[[], SpeechRecognizer]] = RECOGNIZERS,
        generators: Mapping[str, Callable[[], TextGenerator]] = GENERATORS,
        availability: Mapping[str, Callable[[], Notice | None]] = AVAILABILITY,
    ) -> None:
        self._names: dict[EngineKind, list[str]] = {
            EngineKind.DETECTOR: list(detectors),
            EngineKind.RECOGNIZER: list(recognizers),
            EngineKind.GENERATOR: list(generators),
        }
        self._detectors = detectors
        self._recognizers = recognizers
        self._generators = generators
        self._availability = availability

    def engines(self, kind: EngineKind) -> list[EngineOption]:
        names = sorted(self._names[kind], key=lambda name: name == "fake")
        return [self._option(name) for name in names]

    def detector(self, name: str) -> VoiceActivityDetector:
        return self._build(self._detectors, EngineKind.DETECTOR, name)

    def recognizer(self, name: str) -> SpeechRecognizer:
        return self._build(self._recognizers, EngineKind.RECOGNIZER, name)

    def generator(self, name: str) -> TextGenerator:
        return self._build(self._generators, EngineKind.GENERATOR, name)

    def _option(self, name: str) -> EngineOption:
        check = self._availability.get(name)
        reason = check() if check else None
        label = ENGINE_LABELS.get(name, name)
        return EngineOption(
            name, label, available=reason is None, reason=reason, fake=name == "fake"
        )

    def _build[T](self, registry: Mapping[str, Callable[[], T]], kind: EngineKind, name: str) -> T:
        if name not in registry:
            msg = f"No hay ningún motor «{name}» de tipo {kind.value}."
            raise EngineUnavailableError(
                msg, Notice(NoticeCode.ENGINE_MISSING, {"engine": kind.value, "name": name})
            )
        return registry[name]()


@dataclass(frozen=True, slots=True)
class EngineChoice:
    """Qué adaptador usar en cada puerto. Más adelante se leerá de la configuración."""

    audio: str = "fake"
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


def build_audio_devices(choice: EngineChoice | None = None) -> AudioDevices:
    choice = choice or EngineChoice()
    return pick(AUDIO_DEVICES, "sistema de audio", choice.audio)()


def build_text_generator(choice: EngineChoice | None = None) -> TextGenerator:
    choice = choice or EngineChoice()
    return pick(GENERATORS, "modelo de texto", choice.llm)()


def build_session_setup(
    choice: EngineChoice | None = None, folder: Path | None = None
) -> SessionSetup:
    """El caso de uso que prepara las reuniones, con el audio de `choice` y todos los motores."""
    default_folder = folder or documents_folder() / MEETINGS_FOLDER
    return SessionSetup(build_audio_devices(choice), RegistryCatalog(), default_folder)


@dataclass(frozen=True, slots=True)
class PanelChoice:
    """Qué adaptadores usa el panel. `just panel` usa los reales; `--falso`, todo en memoria."""

    audio: str = "wasapi"
    settings: str = "toml"
    archive: str = "markdown"


def run_panel(choice: PanelChoice | None = None, argv: Sequence[str] | None = None) -> int:
    """Construye todo y abre el panel."""
    from meeting_copilot.ui.panel import run  # noqa: PLC0415 - PySide6 solo si se abre el panel

    choice = choice or PanelChoice()
    setup = build_session_setup(EngineChoice(audio=choice.audio))
    store = pick(SETTINGS_STORES, "almacén de configuración", choice.settings)()
    archive = pick(ARCHIVES, "archivo de reuniones", choice.archive)()
    return run(setup, store, archive, argv)
