"""Raíz de composición: elección por nombre y error con un nombre desconocido."""

from __future__ import annotations

import os
from pathlib import Path
from typing import cast

import pytest
from tests.listeners import Recorder
from tests.synth import silence, tone

from meeting_copilot import bootstrap
from meeting_copilot.adapters.asr.parakeet import ParakeetRecognizer
from meeting_copilot.adapters.audio.fake import FakeAudioDevices, FakeAudioSource
from meeting_copilot.adapters.audio.wasapi import WasapiDevices
from meeting_copilot.adapters.llm.fake import FakeTextGenerator
from meeting_copilot.adapters.llm.ollama import OllamaGenerator
from meeting_copilot.adapters.models.catalog import PARAKEET_V3, SILERO, ModelFile, ModelSpec
from meeting_copilot.adapters.models.store import model_dir
from meeting_copilot.adapters.vad.silero import SileroDetector
from meeting_copilot.app.session_setup import SessionSetup
from meeting_copilot.bootstrap import (
    AVAILABILITY,
    DETECTORS,
    GENERATORS,
    RECOGNIZERS,
    EngineChoice,
    RegistryCatalog,
    build_audio_devices,
    build_live_session,
    build_text_generator,
)
from meeting_copilot.core.errors import EngineUnavailableError
from meeting_copilot.core.model import EngineKind, NoticeCode, Speaker


def test_bootstrap_sesion_con_motores_falsos() -> None:
    source = FakeAudioSource(Speaker.YO, [tone(0.5), silence(0.2)])
    session = build_live_session([source], Recorder(), EngineChoice(vad="fake", asr="fake"))
    session.start()
    session.stop()
    assert [u.text for u in session.transcript.utterances] == ["voz de 0.5 s"]


def test_bootstrap_por_defecto() -> None:
    assert build_live_session([], Recorder()) is not None
    assert isinstance(build_text_generator(), FakeTextGenerator)


@pytest.mark.parametrize(
    ("choice", "kind"),
    [
        (EngineChoice(asr="parakeet-v9"), "motor de voz"),
        (EngineChoice(vad="no-existe"), "detector de voz"),
    ],
)
def test_bootstrap_nombre_desconocido(choice: EngineChoice, kind: str) -> None:
    with pytest.raises(ValueError, match=f"{kind}.*Disponibles: fake"):
        build_live_session([], Recorder(), choice)


def test_bootstrap_modelo_de_texto_desconocido() -> None:
    with pytest.raises(ValueError, match="«gpt-nube»"):
        build_text_generator(EngineChoice(llm="gpt-nube"))


def test_bootstrap_dispositivos_de_audio() -> None:
    assert isinstance(build_audio_devices(), FakeAudioDevices)
    assert isinstance(build_audio_devices(EngineChoice(audio="wasapi")), WasapiDevices)
    with pytest.raises(ValueError, match=r"sistema de audio.*fake, wasapi"):
        build_audio_devices(EngineChoice(audio="alsa"))


# ------------------------------------------------- Silero (spec `deteccion-de-voz`)


def fake_silero(root: Path) -> Path:
    """Silero con los tamaños del catálogo y otro contenido: completo pero sin verificar."""
    folder = model_dir(SILERO, root)
    folder.mkdir(parents=True)
    for file in SILERO.files:
        (folder / file.name).write_bytes(b"\0" * file.size)
    return folder


def test_bootstrap_silero_sin_modelo() -> None:
    with pytest.raises(EngineUnavailableError) as error:
        DETECTORS["silero"]()
    assert error.value.notice.code is NoticeCode.MODEL_MISSING
    assert error.value.notice.params == {
        "name": "Silero VAD",
        "command": "just modelos descargar silero",
    }
    assert AVAILABILITY["silero"]() == error.value.notice


def test_bootstrap_silero_fichero_cambiado(empty_models: Path) -> None:
    fake_silero(empty_models)
    assert AVAILABILITY["silero"]() is None  # completo por tamaño: los hashes se miran al crearlo
    with pytest.raises(EngineUnavailableError, match="SHA-256") as error:
        DETECTORS["silero"]()
    assert error.value.notice.code is NoticeCode.MODEL_MISSING


def test_bootstrap_silero_en_los_selectores(empty_models: Path) -> None:
    catalog = RegistryCatalog()
    names = [e.name for e in catalog.engines(EngineKind.DETECTOR)]
    assert names == ["silero", "fake"]
    silero, _ = catalog.engines(EngineKind.DETECTOR)
    assert (silero.label, silero.available) == ("Silero VAD", False)
    assert silero.reason is not None
    assert silero.reason.code is NoticeCode.MODEL_MISSING
    setup = SessionSetup(FakeAudioDevices(), catalog, empty_models)
    assert setup.defaults().detector == "fake"
    fake_silero(empty_models)
    assert setup.defaults().detector == "silero"


def test_bootstrap_silero_comparte_el_modelo(real_models: Path) -> None:
    try:
        first = DETECTORS["silero"]()
    except EngineUnavailableError as exc:
        pytest.skip(str(exc))
    second = DETECTORS["silero"]()
    assert isinstance(first, SileroDetector)
    assert isinstance(second, SileroDetector)
    assert first is not second
    assert first.model is second.model


def test_bootstrap_apaga_la_telemetria_de_onnxruntime() -> None:
    assert os.environ["ORT_DISABLE_TELEMETRY"] == "1"


# ------------------------------------------------- Parakeet (spec `transcripcion`)

SMALL_PARAKEET = ModelSpec(
    id=PARAKEET_V3.id,
    name=PARAKEET_V3.name,
    license=PARAKEET_V3.license,
    repo=PARAKEET_V3.repo,
    revision=PARAKEET_V3.revision,
    files=(ModelFile("encoder-model.int8.onnx", 4, "0" * 64),),
)
"""Parakeet con un fichero pequeño, para no escribir 650 MB en una prueba."""


@pytest.fixture
def small_parakeet(monkeypatch: pytest.MonkeyPatch, empty_models: Path) -> Path:
    monkeypatch.setattr(bootstrap, "PARAKEET_V3", SMALL_PARAKEET)
    folder = model_dir(SMALL_PARAKEET, empty_models)
    folder.mkdir(parents=True)
    (folder / "encoder-model.int8.onnx").write_bytes(bytes(4))
    return folder


def test_bootstrap_parakeet_sin_modelo() -> None:
    with pytest.raises(EngineUnavailableError) as error:
        RECOGNIZERS["parakeet-v3"]()
    assert error.value.notice.code is NoticeCode.MODEL_MISSING
    assert error.value.notice.params == {
        "name": "Parakeet v3",
        "command": "just modelos descargar parakeet-v3",
    }
    assert AVAILABILITY["parakeet-v3"]() == error.value.notice


@pytest.mark.usefixtures("small_parakeet")
def test_bootstrap_parakeet_fichero_danado() -> None:
    assert AVAILABILITY["parakeet-v3"]() is None  # completo por tamaño
    with pytest.raises(EngineUnavailableError) as error:
        RECOGNIZERS["parakeet-v3"]()
    assert error.value.notice.code is NoticeCode.MODEL_MISSING


@pytest.mark.usefixtures("small_parakeet")
def test_bootstrap_parakeet_en_los_selectores_y_por_defecto() -> None:
    catalog = RegistryCatalog()
    names = [e.name for e in catalog.engines(EngineKind.RECOGNIZER)]
    assert names == ["parakeet-v3", "fake"]
    parakeet, _ = catalog.engines(EngineKind.RECOGNIZER)
    assert (parakeet.label, parakeet.available) == ("Parakeet v3", True)
    setup = SessionSetup(FakeAudioDevices(), catalog, Path("reuniones"))
    assert setup.defaults().recognizer == "parakeet-v3"


def test_bootstrap_parakeet_sin_modelo_no_es_el_predeterminado() -> None:
    setup = SessionSetup(FakeAudioDevices(), RegistryCatalog(), Path("reuniones"))
    assert setup.defaults().recognizer == "fake"


def test_bootstrap_parakeet_carga_el_modelo_una_vez(real_models: Path) -> None:
    try:
        first = RECOGNIZERS["parakeet-v3"]()
    except EngineUnavailableError as exc:
        pytest.skip(str(exc))
    second = RECOGNIZERS["parakeet-v3"]()
    assert isinstance(first, ParakeetRecognizer)
    assert isinstance(second, ParakeetRecognizer)
    assert first.model is second.model


class StubParakeet:
    """Modelo inventado: cuenta las cargas sin tocar onnx-asr."""

    loads = 0

    def __init__(self, folder: Path) -> None:
        StubParakeet.loads += 1
        self.folder = folder

    def text(self, samples: object) -> str:
        return ""


def test_bootstrap_parakeet_segunda_reunion_sin_cargar_ni_verificar(
    small_parakeet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verified: list[Path] = []

    def verify(spec: ModelSpec, root: Path) -> list[str]:
        verified.append(root)
        return []

    StubParakeet.loads = 0
    monkeypatch.setattr(bootstrap, "verify", verify)
    monkeypatch.setattr(bootstrap, "ParakeetModel", StubParakeet)
    monkeypatch.setattr(bootstrap, "_PARAKEET_MODELS", {})
    first = RECOGNIZERS["parakeet-v3"]()
    second = RECOGNIZERS["parakeet-v3"]()
    assert isinstance(first, ParakeetRecognizer)
    assert isinstance(second, ParakeetRecognizer)
    assert first.model is second.model
    assert StubParakeet.loads == 1
    assert len(verified) == 1  # los SHA-256 solo antes de cargar
    assert cast(StubParakeet, first.model).folder == small_parakeet


# ------------------------------------------------- modelo de texto (spec `resumen`)


def test_bootstrap_modelo_de_texto_registrado() -> None:
    assert list(GENERATORS) == [bootstrap.TEXT_MODEL_NAME, "fake"]
    generator = GENERATORS[bootstrap.TEXT_MODEL_NAME]()
    assert isinstance(generator, OllamaGenerator)
    assert generator.model == bootstrap.TEXT_MODEL
    assert generator.info() == bootstrap.TEXT_MODEL_INFO


def test_bootstrap_modelo_de_texto_en_el_catalogo() -> None:
    catalog = RegistryCatalog()
    real, fake = catalog.engines(EngineKind.GENERATOR)
    assert (real.name, real.label, real.available, real.fake) == (
        bootstrap.TEXT_MODEL_NAME,
        bootstrap.TEXT_MODEL_INFO.name,
        False,  # `conftest` cierra Ollama
        False,
    )
    assert real.reason is not None
    assert real.reason.code is NoticeCode.SERVER_MISSING
    assert (fake.name, fake.fake) == ("fake", True)
    assert isinstance(catalog.generator("fake"), FakeTextGenerator)


def test_bootstrap_disponibilidad_del_modelo_de_texto_pregunta_a_ollama(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []

    def availability(self: OllamaGenerator) -> None:
        asked.append(self.model)

    monkeypatch.setattr(OllamaGenerator, "availability", availability)
    assert bootstrap.text_model_available() is None
    assert asked == [bootstrap.TEXT_MODEL]
