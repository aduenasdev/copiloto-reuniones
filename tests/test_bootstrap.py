"""Raíz de composición: elección por nombre y error con un nombre desconocido."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from tests.listeners import Recorder
from tests.synth import silence, tone

from meeting_copilot.adapters.audio.fake import FakeAudioDevices, FakeAudioSource
from meeting_copilot.adapters.audio.wasapi import WasapiDevices
from meeting_copilot.adapters.llm.fake import FakeTextGenerator
from meeting_copilot.adapters.models.catalog import SILERO
from meeting_copilot.adapters.models.store import model_dir
from meeting_copilot.adapters.vad.silero import SileroDetector
from meeting_copilot.app.session_setup import SessionSetup
from meeting_copilot.bootstrap import (
    AVAILABILITY,
    DETECTORS,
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
